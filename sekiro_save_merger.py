#!/usr/bin/env python3
"""
Sekiro: Shadows Die Twice - Save Profile Merger Tool
=====================================================
Merges character profiles between two .sl2 save files.
Copies a character slot from one save file into another save file,
handling Steam64 ID patching, MD5 checksum recalculation,
and UI summary updates in the system slot.

File Structure Reference:
- BND4 container with 12 entries:
  - Entries 0-9:  Character save slots (USER_DATA000-009), 0x100010 bytes each
  - Entry 10:     System/profile data (USER_DATA010), 0x60010 bytes
  - Entry 11:     Additional data (USER_DATA011), 0x100020 bytes
- Each entry: 16-byte MD5 checksum + data payload
- Character slot layout:
  - MD5 Checksum(n): 0x300 + (n-1) * 0x100010   (16 bytes)
  - Character Data(n): 0x310 + (n-1) * 0x100010  (0x100000 bytes = 1MB)
  - Steam64 ID(n):    0x34164 + (n-1) * 0x100010 (8 bytes, little-endian)
  - Slot Active Flag:  First 4 bytes of char data = 0xFFFFFFFF if active
- System slot (entry 10):
  - MD5: 0xA003A0, Data: 0xA003B0, Size: 0x60000
  - Steam64 ID at data+0x24 (0xA003D4)
  - Slot count/max at data+0x47, +0x48, +0x49
  - Visibility flags at data+0xD4 to +0xDD (10 bytes, one per slot)
    - 0x01 = visible in game menu, 0x00 = hidden (soft-deleted)
  - Header: data+0x00 .. +0xFF (slot counts, visibility flags, ...)
  - 10 per-slot "Load Game" summary records of 0x218 bytes, starting at data+0x100:
    - Record(n) = data + 0x100 + (n-1) * 0x218
    - Per-record offsets (what the in-game Load Game menu displays):
      - +0x004: Record present flag (1 = has summary)
      - +0x008: Play Time (4 bytes, uint32 LE, seconds)
      - +0x010..: Location / misc fields, face data ("FACE"), ...
      - +0x1E0: Last Saved FILETIME (8 bytes, Windows FILETIME format)
      - +0x1F0: Vitality (4 bytes, int32 LE)
      - +0x1F4: Attack Power (4 bytes, int32 LE)
"""

import hashlib
import struct
import shutil
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

# Fix encoding for Windows console
# (sys.stdout is None when running as a windowed GUI exe, so guard it)
if sys.platform == 'win32' and sys.stdout is not None and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ═══════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════

STEP = 0x100010        # Offset step between consecutive slots
CHAR_DATA_SIZE = 0x100000  # 1MB per character slot
MAX_SLOTS = 10         # Sekiro supports up to 10 save slots

# System slot (entry 10 in BND4)
SYS_MD5_OFF = 0xA003A0
SYS_DATA_OFF = 0xA003B0
SYS_DATA_SIZE = 0x60000

# UI summary record size within system slot
UI_RECORD_SIZE = 0x218
UI_RECORD_BASE = 0x100   # Record(n) = SYS_DATA_OFF + 0x100 + (n-1) * 0x218

# Offsets within system slot data (relative to SYS_DATA_OFF)
SYS_STEAM_ID_OFF = 0x24  # Relative to system data start
SYS_SLOT_COUNT_OFF_1 = 0x47
SYS_SLOT_COUNT_OFF_2 = 0x48
SYS_SLOT_COUNT_OFF_3 = 0x49
SYS_VISIBILITY_OFF = 0xD4  # 10 bytes (one per slot): 0x01=visible, 0x00=hidden

# Offsets within each UI summary record (relative to record start)
UI_REC_PLAYTIME_OFF = 0x008
UI_REC_FILETIME_OFF = 0x1E0
UI_REC_VITALITY_OFF = 0x1F0
UI_REC_ATTACK_OFF = 0x1F4

# Windows FILETIME epoch
FILETIME_EPOCH = datetime(1601, 1, 1)


# ═══════════════════════════════════════════════════════════════
# Helper Functions
# ═══════════════════════════════════════════════════════════════

def slot_md5_offset(slot_num: int) -> int:
    """Get the file offset for slot N's MD5 checksum (1-indexed)."""
    return 0x300 + (slot_num - 1) * STEP

def slot_data_offset(slot_num: int) -> int:
    """Get the file offset for slot N's character data (1-indexed)."""
    return 0x310 + (slot_num - 1) * STEP

def slot_steam_offset(slot_num: int) -> int:
    """Get the file offset for slot N's Steam64 ID (1-indexed)."""
    return 0x34164 + (slot_num - 1) * STEP

def ui_record_offset(slot_num: int) -> int:
    """Get the absolute file offset for slot N's UI summary record in the system slot."""
    return SYS_DATA_OFF + UI_RECORD_BASE + (slot_num - 1) * UI_RECORD_SIZE

def compute_md5(data_block: bytes) -> bytes:
    """Compute MD5 hash of a data block."""
    return hashlib.md5(data_block).digest()

def filetime_to_str(ft: int) -> str:
    """Convert Windows FILETIME to human-readable string."""
    if ft <= 0:
        return "(empty)"
    try:
        dt = FILETIME_EPOCH + timedelta(microseconds=ft // 10)
        return dt.strftime('%Y/%m/%d %H:%M:%S')
    except (OverflowError, ValueError):
        return "(invalid)"

def datetime_to_filetime(dt: datetime) -> int:
    """Convert datetime to Windows FILETIME."""
    delta = dt - FILETIME_EPOCH
    return int(delta.total_seconds() * 10_000_000)

def seconds_to_hms(seconds: int) -> str:
    """Convert seconds to HH:MM:SS string."""
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}"


def resolve_save_path(filepath: str) -> str:
    """Resolve save path, automatically appending S0000.sl2 if a directory is given."""
    if not filepath:
        return filepath
    path = filepath.strip().strip('"').strip("'")
    if os.path.isdir(path):
        candidate = os.path.join(path, "S0000.sl2")
        if os.path.isfile(candidate):
            return candidate
    return path


# ═══════════════════════════════════════════════════════════════
# SL2 File Class
# ═══════════════════════════════════════════════════════════════

class SekiroSaveFile:
    """Represents a Sekiro .sl2 save file."""

    def __init__(self, filepath: str):
        filepath = resolve_save_path(filepath)
        self.filepath = filepath
        with open(filepath, 'rb') as f:
            self.data = bytearray(f.read())

        # Validate BND4 magic
        if self.data[:4] != b'BND4':
            raise ValueError(f"Not a valid BND4 file: {filepath}")

    @property
    def steam_id(self) -> int:
        """Get the Steam64 ID from the system slot."""
        # The system slot stores the profile's Steam ID
        # Try reading from slot 1 first (more reliable)
        for slot in range(1, MAX_SLOTS + 1):
            sid = self.get_slot_steam_id(slot)
            if sid != 0:
                return sid
        return 0

    def get_slot_active(self, slot_num: int) -> bool:
        """Check if a slot has active character data."""
        off = slot_data_offset(slot_num)
        flag = struct.unpack_from('<i', self.data, off)[0]
        return flag == -1  # 0xFFFFFFFF

    def get_slot_visible(self, slot_num: int) -> bool:
        """Check if a slot is visible in the game menu (visibility flag in system slot)."""
        off = SYS_DATA_OFF + SYS_VISIBILITY_OFF + (slot_num - 1)
        return self.data[off] == 0x01

    def set_slot_visible(self, slot_num: int, visible: bool = True):
        """Set the visibility flag for a slot in the system slot data."""
        off = SYS_DATA_OFF + SYS_VISIBILITY_OFF + (slot_num - 1)
        self.data[off] = 0x01 if visible else 0x00

    def get_slot_steam_id(self, slot_num: int) -> int:
        """Get Steam64 ID from a specific slot."""
        off = slot_steam_offset(slot_num)
        return struct.unpack_from('<Q', self.data, off)[0]

    def get_slot_md5(self, slot_num: int) -> bytes:
        """Get stored MD5 checksum for a slot."""
        off = slot_md5_offset(slot_num)
        return bytes(self.data[off:off + 16])

    def get_slot_data(self, slot_num: int) -> bytes:
        """Get the full character data block for a slot."""
        off = slot_data_offset(slot_num)
        return bytes(self.data[off:off + CHAR_DATA_SIZE])

    def get_ui_record(self, slot_num: int) -> bytes:
        """Get the UI summary record for a slot from the system slot."""
        off = ui_record_offset(slot_num)
        return bytes(self.data[off:off + UI_RECORD_SIZE])

    def get_slot_info(self, slot_num: int) -> dict:
        """Get display information for a slot."""
        info = {
            'slot': slot_num,
            'active': self.get_slot_active(slot_num),
            'visible': self.get_slot_visible(slot_num),
            'steam_id': self.get_slot_steam_id(slot_num),
        }

        if info['active']:
            # Read Load Game summary record from system slot (what the game menu shows)
            ui_off = ui_record_offset(slot_num)
            if ui_off + UI_RECORD_SIZE <= len(self.data):
                ft = struct.unpack_from('<q', self.data, ui_off + UI_REC_FILETIME_OFF)[0]
                vit = struct.unpack_from('<I', self.data, ui_off + UI_REC_VITALITY_OFF)[0]
                atk = struct.unpack_from('<I', self.data, ui_off + UI_REC_ATTACK_OFF)[0]
                mpt = struct.unpack_from('<I', self.data, ui_off + UI_REC_PLAYTIME_OFF)[0]
                info['last_saved'] = filetime_to_str(ft)
                info['vitality'] = vit
                info['attack_power'] = atk
                info['menu_playtime'] = seconds_to_hms(mpt)
                info['menu_playtime_seconds'] = mpt

            # Read the real playtime from character data (char_data + 0x33F80)
            char_off = slot_data_offset(slot_num)
            pt_off = char_off + 0x33F80
            if pt_off + 4 <= len(self.data):
                pt = struct.unpack_from('<I', self.data, pt_off)[0]
                info['playtime'] = seconds_to_hms(pt)
                info['playtime_seconds'] = pt

            # Summary is consistent when the menu copy matches the character data
            info['summary_ok'] = info.get('menu_playtime_seconds') == info.get('playtime_seconds')
        else:
            info['last_saved'] = '(empty)'
            info['vitality'] = 0
            info['attack_power'] = 0
            info['playtime'] = '0:00:00'
            info['playtime_seconds'] = 0
            info['menu_playtime'] = '0:00:00'
            info['menu_playtime_seconds'] = 0
            info['summary_ok'] = True

        return info

    def verify_checksums(self):
        """Verify all MD5 checksums in the file."""
        results = []
        for slot in range(1, MAX_SLOTS + 1):
            stored = self.get_slot_md5(slot)
            char_data = self.get_slot_data(slot)
            computed = compute_md5(char_data)
            results.append({
                'slot': slot,
                'stored': stored.hex(),
                'computed': computed.hex(),
                'valid': stored == computed
            })

        # System slot
        sys_stored = bytes(self.data[SYS_MD5_OFF:SYS_MD5_OFF + 16])
        sys_data = bytes(self.data[SYS_DATA_OFF:SYS_DATA_OFF + SYS_DATA_SIZE])
        sys_computed = compute_md5(sys_data)
        results.append({
            'slot': 'System',
            'stored': sys_stored.hex(),
            'computed': sys_computed.hex(),
            'valid': sys_stored == sys_computed
        })

        return results

    def set_slot_data(self, slot_num: int, char_data: bytes):
        """Write character data to a slot."""
        off = slot_data_offset(slot_num)
        self.data[off:off + CHAR_DATA_SIZE] = char_data

    def set_slot_steam_id(self, slot_num: int, steam_id: int):
        """Set Steam64 ID for a specific slot."""
        off = slot_steam_offset(slot_num)
        struct.pack_into('<Q', self.data, off, steam_id)

    def set_ui_record(self, slot_num: int, record: bytes):
        """Write UI summary record for a slot in the system slot."""
        off = ui_record_offset(slot_num)
        self.data[off:off + UI_RECORD_SIZE] = record

    def update_slot_md5(self, slot_num: int):
        """Recompute and update MD5 checksum for a character slot."""
        char_data = self.get_slot_data(slot_num)
        md5 = compute_md5(char_data)
        off = slot_md5_offset(slot_num)
        self.data[off:off + 16] = md5

    def update_system_md5(self):
        """Recompute and update MD5 checksum for the system slot."""
        sys_data = bytes(self.data[SYS_DATA_OFF:SYS_DATA_OFF + SYS_DATA_SIZE])
        md5 = compute_md5(sys_data)
        self.data[SYS_MD5_OFF:SYS_MD5_OFF + 16] = md5

    def update_slot_count(self):
        """Update the slot count fields in the system slot header."""
        count = sum(1 for s in range(1, MAX_SLOTS + 1) if self.get_slot_active(s))
        self.data[SYS_DATA_OFF + SYS_SLOT_COUNT_OFF_1] = count
        self.data[SYS_DATA_OFF + SYS_SLOT_COUNT_OFF_2] = count
        self.data[SYS_DATA_OFF + SYS_SLOT_COUNT_OFF_3] = count

    def activate_slot(self, slot_num: int):
        """Set the slot active flag (first 4 bytes of char data = 0xFFFFFFFF)."""
        off = slot_data_offset(slot_num)
        struct.pack_into('<i', self.data, off, -1)

    def save(self, filepath: str = None):
        """Save the modified data to a file."""
        if filepath is None:
            filepath = self.filepath
        with open(filepath, 'wb') as f:
            f.write(self.data)


# ═══════════════════════════════════════════════════════════════
# Merge Functions
# ═══════════════════════════════════════════════════════════════

def merge_slot(source: SekiroSaveFile, src_slot: int,
               dest: SekiroSaveFile, dst_slot: int) -> SekiroSaveFile:
    """
    Merge a character slot from source file into destination file.

    Steps:
    1. Copy character data from source slot to destination slot
    2. Patch Steam64 ID in the copied slot to match destination file
    3. Ensure slot is activated (active flag)
    4. Set visibility flag so slot appears in game menu
    5. Copy UI summary record from source system slot to destination system slot
    6. Update slot counts
    7. Recompute all affected MD5 checksums

    Args:
        source: Source save file
        src_slot: Source slot number (1-10)
        dest: Destination save file (will be modified)
        dst_slot: Destination slot number (1-10)

    Returns:
        Modified destination SekiroSaveFile
    """
    # Validate inputs
    if not 1 <= src_slot <= MAX_SLOTS:
        raise ValueError(f"Source slot must be 1-{MAX_SLOTS}, got {src_slot}")
    if not 1 <= dst_slot <= MAX_SLOTS:
        raise ValueError(f"Destination slot must be 1-{MAX_SLOTS}, got {dst_slot}")
    if not source.get_slot_active(src_slot):
        raise ValueError(f"Source slot {src_slot} is empty/inactive")

    # Get destination Steam64 ID (from any active slot)
    dest_steam_id = dest.steam_id
    if dest_steam_id == 0:
        raise ValueError("Cannot determine destination file's Steam64 ID")

    print(f"\n{'='*60}")
    print(f"  MERGING: Slot {src_slot} → Slot {dst_slot}")
    print(f"{'='*60}")
    print(f"  Source file Steam ID: {source.steam_id}")
    print(f"  Dest file Steam ID:   {dest_steam_id}")

    # Step 1: Copy character data
    print("\n[1/7] Copying character data...")
    char_data = bytearray(source.get_slot_data(src_slot))
    dest.set_slot_data(dst_slot, bytes(char_data))

    # Step 2: Patch Steam64 ID in the destination slot
    print("[2/7] Patching Steam64 ID...")
    dest.set_slot_steam_id(dst_slot, dest_steam_id)

    # Step 3: Ensure slot is activated
    print("[3/7] Activating slot...")
    dest.activate_slot(dst_slot)

    # Step 4: Set visibility flag so the slot appears in-game menu
    print("[4/7] Setting visibility flag...")
    dest.set_slot_visible(dst_slot, True)

    # Step 5: Copy UI summary record
    print("[5/7] Copying UI summary record...")
    src_ui_record = source.get_ui_record(src_slot)
    dest.set_ui_record(dst_slot, src_ui_record)

    # Step 6: Update slot count in system slot
    print("[6/7] Updating slot counts...")
    dest.update_slot_count()

    # Step 7: Recompute MD5 checksums
    print("[7/7] Recomputing checksums...")
    dest.update_slot_md5(dst_slot)
    dest.update_system_md5()

    print(f"\n✓ Merge completed successfully!")
    return dest


# ═══════════════════════════════════════════════════════════════
# CLI Interface
# ═══════════════════════════════════════════════════════════════

def print_file_info(save: SekiroSaveFile, label: str):
    """Print slot information for a save file."""
    print(f"\n{'─'*70}")
    print(f"  {label}: {save.filepath}")
    print(f"  Steam64 ID: {save.steam_id}")
    print(f"{'─'*70}")
    print(f"  {'Slot':>4s}  {'Status':>8s}  {'Visible':>7s}  {'Playtime':>10s}  {'Vit':>4s}  {'Atk':>4s}  Last Saved")
    print(f"  {'─'*4}  {'─'*8}  {'─'*7}  {'─'*10}  {'─'*4}  {'─'*4}  {'─'*20}")

    mismatches = []
    for slot in range(1, MAX_SLOTS + 1):
        info = save.get_slot_info(slot)
        if info['active']:
            status = "ACTIVE"
            vis = "YES" if info['visible'] else "HIDDEN"
            pt = info.get('playtime', '?')
            if not info.get('summary_ok', True):
                pt = "⚠ " + pt
                mismatches.append(info)
            vit = str(info.get('vitality', '?'))
            atk = str(info.get('attack_power', '?'))
            saved = info.get('last_saved', '?')
        else:
            status = "Empty"
            vis = "—"
            pt = "—"
            vit = "—"
            atk = "—"
            saved = "—"
        print(f"  {slot:>4d}  {status:>8s}  {vis:>7s}  {pt:>10s}  {vit:>4s}  {atk:>4s}  {saved}")

    if mismatches:
        print(f"\n  ⚠ Bản ghi tóm tắt (menu Load Game) không khớp dữ liệu nhân vật:")
        for info in mismatches:
            print(f"    - Slot {info['slot']}: menu game hiện Play Time {info.get('menu_playtime', '?')}"
                  f", dữ liệu nhân vật là {info.get('playtime', '?')}")
        print("    → Menu trong game sẽ hiển thị sai cho các slot này. Merge lại slot đó bằng bản tool mới"
              "\n      hoặc vào game chơi rồi lưu lại để game tự cập nhật.")


def prompt_file_path(prompt_text: str):
    """Prompt the user for a .sl2 file path, with auto-resolution and error handling."""
    while True:
        raw = input(prompt_text).strip().strip('"').strip("'")
        if not raw:
            continue
        if raw.lower() in ('q', 'exit', 'cancel'):
            return None
        resolved = resolve_save_path(raw)
        if os.path.isfile(resolved):
            if resolved != raw:
                print(f"    [i] Tự động chọn file: {resolved}")
            return resolved
        print(f"    ✗ Không tìm thấy file: {raw}")
        print("      (Vui lòng kiểm tra lại đường dẫn hoặc nhập 'q' để quay lại)")


def interactive_info():
    """Display information about character slots in a save file."""
    print("\n" + "─"*60)
    print("  [CHỨC NĂNG: XEM THÔNG TIN FILE SAVE]")
    print("─"*60)
    path = prompt_file_path("[?] Nhập đường dẫn file .sl2 (hoặc 'q' để quay lại): ")
    if not path:
        return
    try:
        save = SekiroSaveFile(path)
        print_file_info(save, "THÔNG TIN FILE SAVE")
    except Exception as e:
        print(f"\n✗ Lỗi khi đọc file: {e}")


def interactive_verify():
    """Calculate and verify MD5 checksums for all slots."""
    print("\n" + "─"*60)
    print("  [CHỨC NĂNG: TÍNH TOÁN & KIỂM TRA MD5 CHECKSUM]")
    print("─"*60)
    path = prompt_file_path("[?] Nhập đường dẫn file .sl2 (hoặc 'q' để quay lại): ")
    if not path:
        return
    try:
        save = SekiroSaveFile(path)
        results = save.verify_checksums()
        print(f"\nBảng đối chiếu Checksum MD5: {save.filepath}")
        print(f"  {'Slot':>6s}  {'Trạng thái':>10s}  {'MD5 lưu trong file':<32s}  {'MD5 tính toán lại':<32s}")
        print(f"  {'─'*6}  {'─'*10}  {'─'*32}  {'─'*32}")
        all_valid = True
        for r in results:
            status = "✓ OK" if r['valid'] else "✗ SAI LỆCH"
            if not r['valid']:
                all_valid = False
            print(f"  {str(r['slot']):>6s}  {status:>10s}  {r['stored']}  {r['computed']}")

        print(f"  {'─'*6}  {'─'*10}  {'─'*32}  {'─'*32}")
        if all_valid:
            print("  ✓ Tất cả mã Checksum MD5 đều hoàn toàn khớp và hợp lệ!")
        else:
            print("  ⚠ CẢNH BÁO: Phát hiện checksum không trùng khớp! File có thể bị lỗi/hỏng.")
    except Exception as e:
        print(f"\n✗ Lỗi khi kiểm tra checksum: {e}")


def interactive_merge():
    """Merge a character slot between two save files (supports either direction)."""
    print("\n" + "─"*60)
    print("  [CHỨC NĂNG: SAO CHÉP / GỘP SLOT NHÂN VẬT GIỮA 2 FILE]")
    print("─"*60)
    print("Vui lòng chọn 2 file .sl2 để làm việc.\n")

    f1_path = prompt_file_path("[?] 1. File thứ nhất (File 1, hoặc 'q' để hủy): ")
    if not f1_path:
        return

    f2_path = prompt_file_path("[?] 2. File thứ hai (File 2, hoặc 'q' để hủy): ")
    if not f2_path:
        return

    try:
        file1 = SekiroSaveFile(f1_path)
        file2 = SekiroSaveFile(f2_path)
    except Exception as e:
        print(f"\n✗ Lỗi khi nạp file: {e}")
        return

    # Display file info for both files
    print_file_info(file1, "FILE 1")
    print_file_info(file2, "FILE 2")

    # Ask for direction
    print("\n" + "─"*60)
    print("  Chọn chiều sao chép nhân vật:")
    print("    1. Từ File 1 ──► File 2 (Lấy từ File 1, ghi đè vào File 2)")
    print("    2. Từ File 2 ──► File 1 (Lấy từ File 2, ghi đè vào File 1)")
    print("─"*60)

    while True:
        direction = input("[?] Nhập chiều muốn gộp (1 hoặc 2, mặc định là 1, hoặc 'q' để hủy): ").strip()
        if direction.lower() in ('q', 'cancel'):
            return
        if direction in ('', '1'):
            source, dest = file1, file2
            src_name, dst_name = "File 1", "File 2"
            break
        elif direction == '2':
            source, dest = file2, file1
            src_name, dst_name = "File 2", "File 1"
            break
        else:
            print("    ✗ Lựa chọn không hợp lệ, vui lòng nhập 1 hoặc 2.")

    print(f"\n[i] Thiết lập chiều: [{src_name}] ──► [{dst_name}]")
    print(f"    - Nguồn: {source.filepath}")
    print(f"    - Đích (sẽ cập nhật): {dest.filepath}")

    # Get source slot
    while True:
        try:
            val = input(f"\n[?] Chọn số slot NGUỒN cần lấy từ {src_name} (1-10, hoặc 'q' để hủy): ").strip()
            if val.lower() in ('q', 'cancel'):
                return
            src_slot = int(val)
            if 1 <= src_slot <= MAX_SLOTS:
                if source.get_slot_active(src_slot):
                    break
                print(f"    ✗ Slot {src_slot} trong {src_name} đang trống/chưa kích hoạt")
            else:
                print(f"    ✗ Số slot phải từ 1 đến {MAX_SLOTS}")
        except ValueError:
            print("    ✗ Vui lòng nhập số hợp lệ")

    # Get destination slot
    while True:
        try:
            val = input(f"[?] Chọn số slot ĐÍCH muốn ghi đè vào {dst_name} (1-10, hoặc 'q' để hủy): ").strip()
            if val.lower() in ('q', 'cancel'):
                return
            dst_slot = int(val)
            if 1 <= dst_slot <= MAX_SLOTS:
                if dest.get_slot_active(dst_slot):
                    confirm = input(f"    ⚠ Slot {dst_slot} trong {dst_name} đang có dữ liệu nhân vật. Bạn có chắc muốn ghi đè? (y/N): ").strip()
                    if confirm.lower() != 'y':
                        continue
                break
            else:
                print(f"    ✗ Số slot phải từ 1 đến {MAX_SLOTS}")
        except ValueError:
            print("    ✗ Vui lòng nhập số hợp lệ")

    # Create backup
    backup_path = dest.filepath + ".backup"
    counter = 1
    while os.path.exists(backup_path):
        backup_path = f"{dest.filepath}.backup{counter}"
        counter += 1
    shutil.copy2(dest.filepath, backup_path)
    print(f"\n[i] Đã tạo file sao lưu an toàn: {backup_path}")

    # Perform merge
    try:
        merge_slot(source, src_slot, dest, dst_slot)
    except Exception as e:
        print(f"\n✗ Gộp slot thất bại: {e}")
        print(f"  Đang khôi phục lại file gốc từ backup...")
        shutil.copy2(backup_path, dest.filepath)
        return

    # Save result
    dest.save(dest.filepath)
    print(f"\n[i] Đã lưu kết quả vào {dst_name}: {dest.filepath}")

    # Verify checksums
    print("\n[i] Đang kiểm tra lại Checksum sau khi ghi...")
    results = dest.verify_checksums()
    all_valid = all(r['valid'] for r in results)
    if all_valid:
        print("  ✓ Tất cả checksum MD5 đều hợp lệ!")
    else:
        for r in results:
            if not r['valid']:
                print(f"  ✗ Lỗi checksum ở Slot {r['slot']}")

    # Display result
    result = SekiroSaveFile(dest.filepath)
    print_file_info(result, f"KẾT QUẢ {dst_name.upper()} SAU KHI GỘP")

    print(f"\n{'='*60}")
    print("  ✓ Hoàn tất! Nhớ tắt Steam Cloud Sync trước khi vào game")
    print("    để Steam không tự động ghi đè file lưu cũ từ đám mây.")
    print(f"{'='*60}\n")


def interactive_mode():
    """Run the tool in interactive menu mode."""
    while True:
        print("\n" + "╔" + "═"*58 + "╗")
        print("║   SEKIRO: SHADOWS DIE TWICE — SAVE PROFILE MANAGER       ║")
        print("║   Công cụ quản lý & gộp profile save game Sekiro         ║")
        print("╚" + "═"*58 + "╝")
        print("  1. Merge Slots (Sao chép / Gộp slot nhân vật giữa 2 file)")
        print("  2. Info (Xem thông tin danh sách nhân vật trong file save)")
        print("  3. Checksum MD5 (Tính toán & Kiểm tra tính toàn vẹn MD5)")
        print("  0. Thoát")
        print("─"*60)

        choice = input("[?] Chọn chức năng (0-3): ").strip()
        if choice == '1':
            interactive_merge()
        elif choice == '2':
            interactive_info()
        elif choice == '3':
            interactive_verify()
        elif choice in ('0', 'q', 'exit'):
            print("\nTạm biệt!\n")
            break
        else:
            print("  ✗ Lựa chọn không hợp lệ, vui lòng nhập 1, 2, 3 hoặc 0.")


def cli_mode():
    """Run the tool with command-line arguments."""
    import argparse

    parser = argparse.ArgumentParser(
        description='Sekiro Save Profile Merger - Copy character slots between .sl2 files'
    )
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # info command
    info_parser = subparsers.add_parser('info', help='Display save file information')
    info_parser.add_argument('file', help='Path to .sl2 save file')

    # verify command
    verify_parser = subparsers.add_parser('verify', help='Verify save file checksums')
    verify_parser.add_argument('file', help='Path to .sl2 save file')

    # merge command
    merge_parser = subparsers.add_parser('merge', help='Merge a slot from source into destination')
    merge_parser.add_argument('source', help='Source .sl2 file path')
    merge_parser.add_argument('dest', help='Destination .sl2 file path')
    merge_parser.add_argument('--src-slot', type=int, required=True, help='Source slot number (1-10)')
    merge_parser.add_argument('--dst-slot', type=int, required=True, help='Destination slot number (1-10)')
    merge_parser.add_argument('--output', '-o', help='Output file path (default: overwrite destination)')
    merge_parser.add_argument('--no-backup', action='store_true', help='Skip creating backup')

    args = parser.parse_args()

    if args.command == 'info':
        save = SekiroSaveFile(args.file)
        print_file_info(save, "FILE INFO")

    elif args.command == 'verify':
        save = SekiroSaveFile(args.file)
        results = save.verify_checksums()
        print(f"\nChecksum verification for: {args.file}")
        print(f"{'Slot':>6s}  {'Status':>8s}  Stored MD5")
        for r in results:
            status = "✓ OK" if r['valid'] else "✗ BAD"
            print(f"{str(r['slot']):>6s}  {status:>8s}  {r['stored']}")

    elif args.command == 'merge':
        source = SekiroSaveFile(args.source)
        dest = SekiroSaveFile(args.dest)

        output_path = args.output or args.dest

        # Backup
        if not args.no_backup and output_path == args.dest:
            backup = args.dest + ".backup"
            shutil.copy2(args.dest, backup)
            print(f"Backup: {backup}")

        merge_slot(source, args.src_slot, dest, args.dst_slot)
        dest.save(output_path)
        print(f"Saved: {output_path}")

        # Verify
        result = SekiroSaveFile(output_path)
        checks = result.verify_checksums()
        if all(c['valid'] for c in checks):
            print("✓ All checksums valid")
        else:
            print("⚠ Some checksums invalid!")
            for c in checks:
                if not c['valid']:
                    print(f"  ✗ Slot {c['slot']}")

    else:
        # No command given, run interactive mode
        interactive_mode()


def main():
    """Main entry point — dispatches to interactive or CLI mode."""
    if len(sys.argv) > 1:
        cli_mode()
    else:
        interactive_mode()


if __name__ == '__main__':
    main()
