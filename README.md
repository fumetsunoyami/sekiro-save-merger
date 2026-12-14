# Sekiro: Shadows Die Twice — Save Profile Merger Tool

Công cụ Python để **đọc thông tin**, **kiểm tra tính toàn vẹn checksum** và **sao chép/gộp nhân vật (profile)** giữa các file save `.sl2` của Sekiro: Shadows Die Twice.

---

## Mục lục

1. [Phiên bản giao diện (GUI / exe portable)](#phiên-bản-giao-diện-gui--exe-portable)
2. [Cài đặt](#cài-đặt)
3. [Bắt đầu nhanh](#bắt-đầu-nhanh)
4. [Hướng dẫn sử dụng chi tiết](#hướng-dẫn-sử-dụng-chi-tiết)
   - [Chế độ tương tác (Interactive Mode)](#chế-độ-tương-tác-interactive-mode)
   - [Chế độ dòng lệnh (CLI Mode)](#chế-độ-dòng-lệnh-cli-mode)
5. [Quy trình gộp file save (Merge Workflow)](#quy-trình-gộp-file-save-merge-workflow)
6. [Vị trí lưu game & Lưu ý Steam Cloud](#vị-trí-lưu-game--lưu-ý-steam-cloud)
7. [Tài liệu kỹ thuật — Cấu trúc file `.sl2`](#tài-liệu-kỹ-thuật--cấu-trúc-file-sl2)
   - [Tổng quan BND4 Container](#tổng-quan-bnd4-container)
   - [Character Slot (Slot nhân vật 1–10)](#character-slot-slot-nhân-vật-110)
   - [System Slot (Entry 10 — USER_DATA010)](#system-slot-entry-10--user_data010)
   - [Cách tính Checksum MD5](#cách-tính-checksum-md5)

---

## Phiên bản giao diện (GUI / exe portable)

Dành cho người dùng phổ thông — không cần cài Python, chỉ cần tải file **`SekiroSaveMerger.exe`** (mục *Releases* trên GitHub) rồi chạy.

**Cách dùng:**

1. **Mở 2 file save** — kéo thả file `S0000.sl2` (hoặc cả thư mục Steam ID) vào ô **.SL2** ở panel *Save 1* và *Save 2*, hoặc nhấn vào ô đó để chọn file. Ô đường dẫn có thể sửa tay rồi nhấn **Enter** để tải lại.
2. **Xem thông tin** — mỗi panel hiện Steam64 ID và 10 slot (Last Saved, Play Time, Vitality, Attack, trạng thái *Hiện trong game* / *Đang ẩn*).
3. **Kéo một slot thả vào slot khác** (sang file bên kia hoặc trong cùng file) → xác nhận → slot đích được đánh dấu **★ chưa lưu**. Steam64 ID, cờ hiển thị và checksum được xử lý tự động.
4. Nhấn **LƯU FILE** ở panel vừa thay đổi. Tool tự tạo file `.backup` trước khi ghi và kiểm tra lại checksum. Nút **⟳** tải lại file (bỏ thay đổi chưa lưu).

> [!IMPORTANT]
> Nhớ **tắt Steam Cloud** trước khi vào game (xem [mục Steam Cloud](#vị-trí-lưu-game--lưu-ý-steam-cloud)).

**Chạy GUI từ mã nguồn / tự build exe:**

```bash
pip install ".[gui]"        # cài kèm PySide6
sekiro-merge-gui            # hoặc: python sekiro_merger_gui.py

build_exe.bat               # build exe portable → dist\SekiroSaveMerger.exe
```

---

## Cài đặt

**Yêu cầu:** Python 3.8+ đã được cài sẵn trên máy.

### Cách 1: Cài đặt qua pip (Khuyến nghị — dùng được ở mọi nơi)

```bash
git clone https://github.com/fumetsunoyami/sekiro-save-merger.git
cd sekiro-save-merger
pip install .
```

Sau khi cài xong, bạn có thể chạy từ **bất kỳ thư mục nào** trên terminal:

```bash
# Mở menu tương tác
sekiro-merge

# Hoặc dùng CLI trực tiếp
sekiro-merge info "C:\Users\...\S0000.sl2"
sekiro-merge merge "source.sl2" "dest.sl2" --src-slot 1 --dst-slot 6
```

> [!TIP]
> Nếu muốn chỉnh sửa code và test ngay mà không cần cài lại, dùng **editable install**:
> ```bash
> pip install -e .
> ```

### Cách 2: Chạy trực tiếp (không cần cài đặt)

```bash
git clone https://github.com/fumetsunoyami/sekiro-save-merger.git
cd sekiro-save-merger

# Chạy menu tương tác
python sekiro_save_merger.py

# Hoặc CLI
python sekiro_save_merger.py info "path/to/S0000.sl2"
```

### Gỡ cài đặt

```bash
pip uninstall sekiro-save-merger
```

---

## Bắt đầu nhanh

```bash
# Sau khi cài đặt → chạy menu tương tác
sekiro-merge
```

Chọn **1** để merge nhân vật, **2** để xem thông tin, **3** để kiểm tra checksum.

> [!IMPORTANT]
> **Luôn tắt Steam Cloud Sync trước khi thao tác** để Steam không tự động ghi đè file save từ đám mây.
> Tool sẽ **tự tạo file backup** (`.backup`) trước mỗi lần ghi đè, nhưng bạn vẫn nên sao lưu thủ công cho chắc.

---

## Hướng dẫn sử dụng chi tiết

### Chế độ tương tác (Interactive Mode)

Chạy tool mà không kèm tham số:

```bash
sekiro-merge                    # nếu đã pip install
python sekiro_save_merger.py    # nếu chạy trực tiếp
```

Hiện menu chính với 4 lựa chọn:

```
╔══════════════════════════════════════════════════════════╗
║   SEKIRO: SHADOWS DIE TWICE — SAVE PROFILE MANAGER     ║
╚══════════════════════════════════════════════════════════╝
  1. Merge Slots (Sao chép / Gộp slot nhân vật giữa 2 file)
  2. Info (Xem thông tin danh sách nhân vật trong file save)
  3. Checksum MD5 (Tính toán & Kiểm tra tính toàn vẹn MD5)
  0. Thoát
```

#### 1. Merge Slots — Sao chép nhân vật giữa 2 file

Quy trình từng bước khi chọn **1**:

1. **Nhập 2 đường dẫn file `.sl2`** (File 1 và File 2).
2. Tool hiển thị **bảng thông tin 10 slot** của cả hai file để bạn xem trước.
3. **Chọn chiều sao chép:**
   - `1` = Lấy từ File 1 ──► ghi vào File 2
   - `2` = Lấy từ File 2 ──► ghi vào File 1
4. **Chọn số slot nguồn** (slot có nhân vật muốn lấy).
5. **Chọn số slot đích** (vị trí sẽ ghi đè). Nếu slot đích đã có dữ liệu, tool sẽ **hỏi xác nhận** trước khi ghi đè.
6. Tool tự tạo **backup file** (`.backup`) rồi tiến hành merge tự động.
7. Hiển thị **kết quả** và xác nhận checksum hợp lệ.

> [!TIP]
> Khi nhập đường dẫn, bạn có thể nhập **thư mục Steam ID** (ví dụ `76561198000000000`) thay vì đường dẫn đầy đủ — tool sẽ tự tìm file `S0000.sl2` bên trong.

#### 2. Info — Xem thông tin file save

Chọn **2** rồi nhập đường dẫn file. Tool hiển thị bảng:

```
  Slot    Status  Visible    Playtime   Vit   Atk  Last Saved
  ────  ────────  ───────  ──────────  ────  ────  ────────────────────
     1    ACTIVE      YES    34:25:39    20    38  2026/02/21 19:42:54
     2    ACTIVE   HIDDEN     0:01:48    10     1  2026/04/12 16:35:13
     3     Empty        —           —     —     —  —
   ...
```

- **Status**: `ACTIVE` = có nhân vật, `Empty` = slot trống.
- **Visible**: `YES` = hiện trong game, `HIDDEN` = slot bị ẩn (game xóa kiểu soft-delete).
- **Playtime**: Tổng thời gian chơi.
- **Vit / Atk**: Chỉ số Vitality (máu) / Attack Power (lực tấn công).
- **Last Saved**: Thời điểm lưu game gần nhất.

#### 3. Checksum MD5 — Kiểm tra tính toàn vẹn

Chọn **3** rồi nhập đường dẫn file. Tool tính lại MD5 từ dữ liệu và so sánh với MD5 lưu trong file:

- **✓ OK**: Checksum khớp, dữ liệu nguyên vẹn.
- **✗ SAI LỆCH**: Dữ liệu đã bị thay đổi hoặc file hỏng.

---

### Chế độ dòng lệnh (CLI Mode)

Dùng khi muốn thao tác nhanh hoặc tích hợp vào script khác. Các ví dụ dưới dùng `sekiro-merge` (đã pip install); thay bằng `python sekiro_save_merger.py` nếu chạy trực tiếp.

#### Xem thông tin file save

```bash
sekiro-merge info "C:\Users\...\76561198000000000\S0000.sl2"
```

#### Kiểm tra checksum

```bash
sekiro-merge verify "C:\Users\...\76561198000000000\S0000.sl2"
```

#### Merge slot giữa 2 file

```bash
# Chép Slot 1 từ file nguồn sang Slot 6 của file đích
sekiro-merge merge "source.sl2" "dest.sl2" --src-slot 1 --dst-slot 6

# Xuất ra file mới (không ghi đè file gốc)
sekiro-merge merge "source.sl2" "dest.sl2" --src-slot 1 --dst-slot 6 -o "result.sl2"

# Merge không tạo backup
sekiro-merge merge "source.sl2" "dest.sl2" --src-slot 1 --dst-slot 6 --no-backup
```

---

## Quy trình gộp file save (Merge Workflow)

Khi thực hiện merge, tool tiến hành **7 bước** tự động:

```mermaid
flowchart TD
    A["1. Copy 1MB Character Data từ Slot nguồn sang Slot đích"] --> B["2. Patch lại Steam64 ID cho khớp với file đích"]
    B --> C["3. Bật cờ Active Flag (FF FF FF FF) ở Slot đích"]
    C --> C2["4. Bật cờ Visibility Flag (01) để slot hiện trong game"]
    C2 --> D["5. Copy bản ghi UI Summary sang System Slot đích"]
    D --> E["6. Cập nhật Slot Count trong System Slot"]
    E --> F["7. Tính lại MD5 cho Slot đích + System Slot"]
    F --> G["✓ Hoàn tất — File hợp lệ, sẵn sàng chơi"]
```

**Giải thích từng bước:**

| Bước | Thao tác | Mục đích |
|:----:|----------|----------|
| 1 | Copy toàn bộ 1MB dữ liệu nhân vật | Chuyển trạng thái game, vị trí đứng, túi đồ, skill, v.v. |
| 2 | Ghi đè Steam64 ID ở slot đích | Đảm bảo game nhận ra đúng tài khoản sở hữu |
| 3 | Đặt 4 byte đầu = `FF FF FF FF` | Báo cho game biết slot này có nhân vật (không phải trống) |
| 4 | Đặt byte visibility = `01` | Cho slot hiện trong menu Load Game (game dùng soft-delete, slot ẩn vẫn có data) |
| 5 | Copy bản ghi UI từ System Slot nguồn | Giúp menu Load Game hiển thị đúng Vitality, Attack, Last Saved |
| 6 | Đếm lại tổng slot đang hoạt động | Cập nhật 3 byte `Slot Count` trong System Slot |
| 7 | Tính lại mã MD5 | Game dùng MD5 để kiểm tra file có bị hỏng không |

> [!NOTE]
> Nếu menu Load Game hiển thị thông số chưa đúng ngay sau khi merge, chỉ cần **vào game chơi rồi thoát ra** — game sẽ tự cập nhật lại UI Summary từ dữ liệu nhân vật.

---

## Vị trí lưu game & Lưu ý Steam Cloud

### Vị trí file save trên máy tính

```
%APPDATA%\Sekiro\<Steam64_ID>\S0000.sl2
```

Ví dụ:
```
C:\Users\<Tên_bạn>\AppData\Roaming\Sekiro\76561198000000000\S0000.sl2
```

### Cách tắt Steam Cloud Sync (BẮT BUỘC trước khi merge)

1. Mở **Steam** → Chuột phải vào **Sekiro: Shadows Die Twice** → **Properties**.
2. Tab **General** → Tắt **"Keep games saves in the Steam Cloud..."**.
3. Thực hiện merge.
4. Vào game để game tải dữ liệu mới.
5. Có thể bật lại Steam Cloud sau khi đã kiểm tra kết quả.

> [!CAUTION]
> Nếu không tắt Steam Cloud, Steam có thể **tự động ghi đè** file save vừa merge bằng bản cloud cũ, khiến mất toàn bộ công sức.

---

## Tài liệu kỹ thuật — Cấu trúc file `.sl2`

Phần này dành cho người muốn tìm hiểu hoặc tự dùng HxD/hex editor để thao tác thủ công.

### Tổng quan BND4 Container

File `.sl2` là container định dạng **BND4** (4 byte đầu = chuỗi `BND4`), chứa 12 entries:

| Entry | Tên | Mô tả | Kích thước (bytes) |
|:-----:|-----|--------|:------------------:|
| 0–9 | `USER_DATA000` – `009` | 10 slot nhân vật | `0x100010` mỗi entry |
| 10 | `USER_DATA010` | System/profile data (UI summary) | `0x60010` |
| 11 | `USER_DATA011` | Dữ liệu phụ | `0x100020` |

Mỗi entry đều bắt đầu bằng **16 bytes MD5 Checksum** rồi đến **phần dữ liệu chính** (payload).

---

### Character Slot (Slot nhân vật 1–10)

Mỗi slot có cấu trúc giống hệt nhau, dịch chuyển đều theo **bước nhảy cố định**:

$$\text{Step} = \text{0x100010} \text{ bytes} \approx \text{1MB}$$

#### Công thức offset cho Slot $n$ ($n = 1$ đến $10$)

| Thành phần | Kích thước | Offset bắt đầu | Ghi chú |
|:-----------|:----------:|:----------------|:--------|
| **MD5 Checksum** | 16 bytes | `0x300 + (n-1) × 0x100010` | Hash MD5 của 1MB data bên dưới |
| **Character Data** | 1 MB | `0x310 + (n-1) × 0x100010` | Toàn bộ dữ liệu nhân vật |
| **Active Flag** | 4 bytes | `0x310 + (n-1) × 0x100010` | 4 byte đầu tiên của Character Data |
| **Steam64 ID** | 8 bytes | `0x34164 + (n-1) × 0x100010` | uint64 Little-Endian |
| **Playtime** | 4 bytes | `0x34290 + (n-1) × 0x100010` | uint32 LE, tính bằng giây |

#### Ví dụ tọa độ thực tế

**Slot 1:**
- MD5: `0x00000300 – 0x0000030F`
- Data: `0x00000310 – 0x0010030F`
- Steam64 ID: `0x00034164 – 0x0003416B`
- Playtime: `0x00034290 – 0x00034293`

**Slot 2** (cộng thêm `0x100010`):
- MD5: `0x00100310 – 0x0010031F`
- Data: `0x00100320 – 0x0020031F`
- Steam64 ID: `0x00134174 – 0x0013417B`
- Playtime: `0x001342A0 – 0x001342A3`

#### Cờ kích hoạt Slot (Active Flag)

| Giá trị Hex | Decimal | Ý nghĩa |
|:-----------:|:-------:|---------|
| `FF FF FF FF` | -1 | **BẬT** — Slot có dữ liệu nhân vật (nhưng có thể bị ẩn bởi Visibility Flag) |
| `00 00 00 00` | 0 | **TẮT** — Slot trống, không có dữ liệu |

---

### System Slot (Entry 10 — USER_DATA010)

Nằm ngay sau 10 slot nhân vật. Chứa cấu hình chung và thông tin tóm tắt UI hiển thị ở menu **Load Game**.

| Thành phần | Vị trí tuyệt đối | Kích thước | Ghi chú |
|:-----------|:-----------------:|:----------:|:--------|
| **MD5 Checksum** | `0xA003A0` | 16 bytes | Hash MD5 của 384KB data |
| **Data Payload** | `0xA003B0` | `0x60000` = 384 KB | Dữ liệu hệ thống |
| **Steam64 ID** | `0xA003D4` | 8 bytes | `Data + 0x24` |
| **Slot Count** (byte 1) | `0xA003F7` | 1 byte | `Data + 0x47` |
| **Slot Count** (byte 2) | `0xA003F8` | 1 byte | `Data + 0x48` |
| **Slot Count** (byte 3) | `0xA003F9` | 1 byte | `Data + 0x49` |

#### Visibility Flags (Cờ hiển thị Slot)

Nằm tại **10 bytes liên tiếp** từ `Data + 0xD4` đến `Data + 0xDD`, mỗi byte tương ứng với 1 slot:

| Vị trí tuyệt đối | Slot | Giá trị |
|:-----------------:|:----:|---------|
| `0xA00484` | 1 | `0x01` = hiện, `0x00` = ẩn |
| `0xA00485` | 2 | `0x01` = hiện, `0x00` = ẩn |
| `0xA00486` | 3 | ... |
| ... | ... | ... |
| `0xA0048D` | 10 | `0x01` = hiện, `0x00` = ẩn |

> [!IMPORTANT]
> Khi game **xóa nhân vật**, nó chỉ set byte visibility = `0x00` (soft-delete), dữ liệu nhân vật vẫn còn nguyên.
> Khi **New Game**, game ghi đè lên slot ẩn đầu tiên và set visibility = `0x01`.
> Vì vậy khi merge vào slot trống, **bắt buộc phải set visibility = `0x01`** để slot hiện trong game.

> [!NOTE]
> Cả 3 byte Slot Count luôn mang **cùng một giá trị** bằng tổng số slot đang hoạt động (ví dụ `0x05` nếu có 5 nhân vật).

#### Load Game Summary Records (bản ghi hiển thị ở menu Load Game)

Sau phần header (`Data + 0x00` → `Data + 0xFF`) là **10 bản ghi tóm tắt**, mỗi bản ghi dài `0x218` bytes (536 bytes), **bắt đầu tại `Data + 0x100`**. Menu Load Game của game đọc toàn bộ thông tin hiển thị (Play Time, địa điểm, Last Saved, Vitality, Attack) từ đây, **không** đọc từ Character Data.

$$\text{Record}(n) = \text{0xA003B0} + \text{0x100} + (n-1) \times \text{0x218}$$

| Offset trong record | Kích thước | Dữ liệu | Kiểu dữ liệu |
|:-------------------:|:----------:|----------|:-------------:|
| `+0x004` | 4 bytes | Cờ có bản ghi (`1` = có) | uint32 LE |
| `+0x008` | 4 bytes | Play Time (giây) | uint32 LE |
| `+0x010…` | — | Địa điểm, dữ liệu khuôn mặt (`FACE`), … | — |
| `+0x1E0` | 8 bytes | Thời điểm lưu (Last Saved) | Windows FILETIME |
| `+0x1F0` | 4 bytes | Vitality (Máu) | uint32 LE |
| `+0x1F4` | 4 bytes | Attack Power (Lực chiến) | uint32 LE |

**Ví dụ — Slot 1:**
- Record bắt đầu: `0xA003B0 + 0x100` = `0xA004B0`
- Play Time: `0xA004B8` · Last Saved: `0xA00690` · Vitality: `0xA006A0` · Attack Power: `0xA006A4`

> [!WARNING]
> Khi merge phải copy **nguyên vẹn cả 0x218 bytes** của bản ghi. Nếu căn sai vị trí bắt đầu (bản cũ của tool dùng `Data + n × 0x218`), menu sẽ hiện Play Time / địa điểm sai và còn ghi đè lên đầu bản ghi của slot kế tiếp.

---

### Cách tính Checksum MD5

Game dùng **MD5 tiêu chuẩn** (16 bytes = 128 bit) để kiểm tra tính toàn vẹn:

```
[16 bytes MD5] [═══════════ Payload Data ═══════════]
      ▲                        │
      └─────── hash MD5 ───────┘
```

| Đối tượng | Vùng dữ liệu để hash | Kết quả ghi vào |
|-----------|----------------------|-----------------|
| Slot nhân vật $n$ | 1MB bắt đầu từ `0x310 + (n-1) × 0x100010` | 16 bytes tại `0x300 + (n-1) × 0x100010` |
| System Slot | 384KB từ `0xA003B0` đến `0xA603AF` | 16 bytes tại `0xA003A0` |

**Ví dụ Python:**
```python
import hashlib

# Tính MD5 cho Slot 1
slot1_data = file_bytes[0x310 : 0x310 + 0x100000]
md5_hash = hashlib.md5(slot1_data).digest()  # 16 bytes
# Ghi md5_hash vào vị trí 0x300
```
