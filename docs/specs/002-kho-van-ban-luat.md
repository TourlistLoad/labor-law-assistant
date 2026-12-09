# 002: Kho văn bản luật

## Vì sao cần
Chủ repo cần một kho văn bản luật có cấu trúc (Chương/Điều/Khoản, kèm trích dẫn) để học RAG
ở các spec sau. Kho này phục vụ việc học, **chưa cần chuẩn pháp lý**: không kiểm tra hiệu lực
văn bản, và không sửa lỗi OCR trong code.

## Điều kiện tiên quyết
`data/raw/blld-2019.docx` là bản OCR. Hai PR dữ liệu đã sửa những chỗ OCR làm hỏng cấu trúc:

- PR #20: sửa số khoản;
- PR #21: gộp tên Mục 3 Chương VII đang bị tách làm hai đoạn.

Đo lại trên main c0d878c theo đúng các quy tắc bên dưới: **0 lỗi** ở cả hai văn bản.
Spec giả định dữ liệu đúng như vậy. Nếu sau này dữ liệu đổi và build báo lỗi, thì **sửa dữ liệu,
không nới quy tắc**.

## Số liệu làm căn cứ
Đo ngày 2026-12-04 trên main c0d878c, bằng `zipfile` + `ElementTree` và theo đúng các quy tắc
của spec này.

- **Đoạn** là `w:p` còn chữ sau khi chuẩn hóa (NFC, thu khoảng trắng, bỏ khoảng trắng hai đầu).
  Mọi con số trong spec đếm theo định nghĩa này.
- **Thân văn bản** là phạm vi định nghĩa ở mục "Nhận diện".
- **Toàn file** là mọi `w:p` và `w:tbl` là **con trực tiếp của `w:body`** trong
  `word/document.xml`. Đoạn nằm trong ô bảng không được tính; nếu tính cả chúng thì ND 145 có
  2257 đoạn thay vì 1546. Cách đếm này trùng với block của `read_docx`, vì mỗi bảng là một block
  nguyên khối.
- **Độ dài** là `len(text)` của đơn vị đầu ra. Độ dài theo Điều là `len` của các `text` trong
  Điều đó, nối bằng `\n`.

| Số liệu | Phạm vi | `blld-2019.docx` | `nd-145-2020.docx` |
|---|---|---|---|
| Đoạn / bảng / hình | toàn file | 1313 / 0 / 0 | 1546 / 43 / 4 |
| Phần mở đầu (trước Chương đầu tiên) | mở đầu | 1 đoạn | 9 đoạn, 1 bảng |
| Phụ lục (từ đoạn `Phụ lục I`) | phụ lục | không có | 502 đoạn, 39 bảng; mẫu biểu trong đó lại có `Điều 1.` |
| Dòng Chương | thân | 17 (I–XVII), tên cùng đoạn | 12; `Chương XI` xuất hiện 2 lần; tên ở đoạn kế tiếp |
| Mục | thân | 24, tên cùng đoạn | 19, tên ở đoạn kế tiếp |
| Điều | thân | 220, liên tục 1–220 | 115, liên tục 1–115 |
| Bảng | thân | 0 | 3: Điều 55 khoản 1, Điều 55 khoản 2, Điều 115 (khối "Nơi nhận"/chữ ký) |
| Hình | thân | 0 | 4: Điều 56 khoản 1 và 2, Điều 57 khoản 1 và 2 |
| Khoản dạng `N.\t…` / `N.Chữ` (chữ gốc, trước khi thu khoảng trắng) | thân | 0 / 0 | 179 / 2 |
| Đoạn có đánh số tự động thật (`numId` khác 0) | toàn file | 0 | 0 (2 đoạn có `numId=0`, rỗng, nằm trong phụ lục) |
| `“` giữa đoạn (không mở trích dẫn) | thân | 1: rác OCR `TT“ TT…` trong Điều 83 | 1: trích dẫn trong dòng ở Điều 23 khoản 1 |
| Nhãn điểm sai do OCR ở đầu đoạn (`8)`, `ø)`, `ï)`, `Ð)`, `ở)`, `3)`…) | thân | ít nhất 16 | 0 |
| Đơn vị đầu ra (trong đó `clause: null`) | thân | 682 (49) | 402 (35) |
| Độ dài theo đơn vị: min / median / max | thân | 11 / 189.5 / 4526 (Điều 219 khoản 1) | 40 / 286 / 4021 (Điều 8 khoản 4) |
| Độ dài theo Điều: min / median / max | thân | 60 / 642.5 / 7188 (Điều 219) | 117 / 1117 / 8621 (Điều 8) |

Ghi chú:

- Nhãn điểm sai được ghi "ít nhất", vì chỉ đếm được các nhãn không phải chữ cái hợp lệ. Một nhãn
  bị OCR thành một chữ cái hợp lệ khác (ví dụ `đ)` lặp lại) thì không đếm được.
- Trích dẫn trong Điều 219 BLLĐ (văn bản sửa luật khác) có 4 chỗ:
  - Khoản 1 chứa 3 trích dẫn: Điều 54 và Điều 55 Luật Bảo hiểm xã hội (mỗi điều có khoản 1, 2…
    riêng), và khoản 1 Điều 73 (mở bằng `“1.`).
  - Khoản 2 chứa trích dẫn Điều 32 Bộ luật Tố tụng dân sự, có các khoản `1.`, `1a.`, `1b.`, `1c.`.
  - Ngoài trích dẫn, Điều 219 chỉ có khoản 1 và khoản 2, không có phần dẫn đầu.

## Hành vi mong muốn

### Gọi lệnh

    uv run lla corpus build

- Không có tham số. Không đọc `.env`, không gọi mạng, không gọi LLM.
- Danh mục văn bản cố định trong code:

  | id | File đầu vào | Tên dùng trong trích dẫn |
  |---|---|---|
  | `blld-2019` | `data/raw/blld-2019.docx` | Bộ luật Lao động 2019 |
  | `nd-145-2020` | `data/raw/nd-145-2020.docx` | Nghị định 145/2020/NĐ-CP |

- Chỉ hỗ trợ `.docx`. File khác trong `data/raw/` bị bỏ qua, vì danh mục là cố định.
- Đường dẫn đầu vào (`data/raw/…`) và đầu ra (`data/corpus/…`) là **đường dẫn tương đối, tính từ
  thư mục làm việc** lúc chạy lệnh. Không đổi chúng thành đường dẫn cứng hay tính theo vị trí
  file mã nguồn.
- Ghi chú cho PR (c): `main()` trong `src/labor_law_assistant/cli.py` hiện luôn gọi `_ask`. PR (c)
  phải rẽ nhánh theo `args.command`. Nhánh `corpus build` không dùng `env` hay `ask`.

### Ranh giới đọc docx
- `read_docx(path) -> list[Block]` là hàm duy nhất import thư viện docx. Thư viện là
  `python-docx`, theo [ADR 002](../decisions/002-thu-vien-doc-docx.md).
- `Block` là một trong ba loại: đoạn văn bản, bảng, hình. Các block giữ đúng thứ tự trong thân
  tài liệu.
- Đoạn rỗng sau chuẩn hóa không sinh block đoạn.
- Một `w:p` vừa có chữ vừa có hình sinh ra **block đoạn trước, block hình sau** (mỗi hình một
  block). Một `w:p` chỉ có hình thì chỉ sinh block hình.
- Đoạn có đánh số tự động thật (`numPr` với `numId` khác 0) được đánh dấu để bộ tách cảnh báo, vì
  số đó không nằm trong chữ.
- Bộ tách Chương/Điều/Khoản nhận `list[Block]` và **không import** thư viện docx hay thư viện đọc
  XML.

### Chuẩn hóa chữ
Mỗi đoạn được chuẩn hóa trước khi nhận diện, theo thứ tự:

1. Chuyển sang Unicode NFC.
2. Thay mọi chuỗi khoảng trắng liên tiếp (gồm tab, xuống dòng trong đoạn) bằng một dấu cách.
3. Bỏ khoảng trắng hai đầu.

Ví dụ: `2.\tHợp đồng` thành `2. Hợp đồng`.

### Nhận diện
Chỉ xét **đầu đoạn**. Một chữ "Điều 35" nằm giữa câu không bao giờ là tiêu đề.

**Thân văn bản** bắt đầu từ tiêu đề Chương đầu tiên. Nó kết thúc ngay trước đoạn đầu tiên có toàn
bộ chữ là `Phụ lục <số La Mã>`, hoặc ở cuối tài liệu nếu không có đoạn như vậy. Phần trước và phần
sau thân văn bản không được tách.

| Loại | Quy tắc |
|---|---|
| Chương | Toàn đoạn là `Chương <số La Mã>`, có thể kèm tên ở sau (xem quy tắc tên bên dưới). `Chương trình …` không khớp nên là nội dung |
| Mục | Toàn đoạn là `Mục <số hoặc số La Mã>`, có thể kèm tên ở sau. Quy tắc tên giống Chương. Mục được nhận diện để không lẫn vào nội dung, và không xuất ra file |
| Điều | Đoạn bắt đầu bằng `Điều <số>.`, **có dấu chấm** ngay sau số. Tiêu đề Điều là phần chữ còn lại sau dấu chấm, đã bỏ khoảng trắng. Đoạn `Điều 31 của Bộ luật này;` (không có dấu chấm sau số) là nội dung |
| Khoản | Chỉ xét bên trong một Điều. Đoạn bắt đầu bằng `<số>.` và ký tự ngay sau dấu chấm không phải chữ số. Ví dụ `2. Hợp đồng` là khoản; `1.000.000 đồng` không phải khoản |
| Điểm | Không nhận diện. `a)`, `b)`… nằm trong nội dung của khoản |
| Trích dẫn | Bắt đầu khi đoạn mở đầu bằng `“` (U+201C). Kết thúc ở đoạn đầu tiên có chứa `”` (U+201D), kể cả khi đó chính là đoạn mở. `“` nằm giữa đoạn **không** mở trích dẫn |

**Tên Chương/Mục:**

- *Tên cùng đoạn*: phần chữ sau số La Mã/số, đã bỏ dấu `-` ở đầu và bỏ khoảng trắng, phải **viết
  hoa toàn bộ** (`tên == tên.upper()`). Ví dụ `Mục 2 - NGƯỜI LAO ĐỘNG CAO TUÔI` là tiêu đề. Nếu
  tên không viết hoa toàn bộ, ví dụ `Chương II của Bộ luật này …`, thì đoạn đó **không phải** tiêu
  đề mà là nội dung.
- *Tên ở đoạn kế tiếp*: khi đoạn tiêu đề chỉ có `Chương XI` hoặc `Mục 1`, thì **đoạn kế tiếp** là
  tên và không vào nội dung, với hai điều kiện:
  - đoạn đó không khớp mẫu Chương, Mục hay Điều;
  - đoạn đó **viết hoa toàn bộ** (`tên == tên.upper()`), giống tên cùng đoạn.

  Nếu một trong hai điều kiện không thỏa, thì Chương/Mục coi như không có tên, và đoạn kế tiếp
  được xử lý như đoạn thường. Nếu đó là tiêu đề thì nhận như tiêu đề. Nếu đó là nội dung thì rơi
  vào lỗi "nội dung trước Điều đầu tiên" (xem đoạn dưới).
  "Đoạn" ở đây hiểu theo định nghĩa trên, nên các `w:p` rỗng không được tính. Trên dữ liệu thật,
  cả 31 tên ở đoạn kế tiếp của ND 145 đều viết hoa.

**Tiêu đề đóng đơn vị hiện tại.** Mỗi tiêu đề Chương, Mục hoặc Điều kết thúc đơn vị đang mở, nên
không đoạn nào sau tiêu đề bị nối vào đơn vị trước nó. Sau tiêu đề Chương/Mục (và tên của nó),
đoạn kế tiếp phải là tiêu đề Chương, Mục hoặc Điều. Một đoạn nội dung nằm ở đó là **lỗi dữ liệu**
(xem bảng Lỗi).

**Trích dẫn.** Mọi đoạn từ đoạn mở đến đoạn đóng là nội dung của **khoản, hoặc phần dẫn đầu, đang
chứa trích dẫn**. Bên trong trích dẫn:

- không nhận diện Chương, Mục, Điều, Khoản;
- các dòng số không tính vào kiểm tra số khoản.

Ví dụ thật: Điều 219 BLLĐ chỉ ra 2 đơn vị, khoản 1 và khoản 2. Mỗi đơn vị bao trọn các trích dẫn
của nó, kể cả các dòng `“Điều 54.`, `1.`, `1a.` bên trong.

**Nội dung.** Mọi đoạn không phải tiêu đề được nối vào nội dung của đơn vị hiện tại, cách nhau bằng
`\n`. Đoạn tiêu đề khoản (`1. …`) là dòng đầu của nội dung khoản đó, và số khoản được giữ trong chữ.

### Đơn vị đầu ra (mức Khoản)
- Mỗi khoản là một đơn vị.
- Các đoạn của một Điều nằm sau tiêu đề Điều và trước khoản 1 là **phần dẫn đầu**. Phần này là một
  đơn vị với `clause: null`, nếu nó có chữ. Một Điều không có khoản nào thì cả Điều là một đơn vị
  `clause: null`.
- Một Điều phải có ít nhất một đơn vị. Điều chỉ có tiêu đề là lỗi dữ liệu. Điều chỉ có bảng hoặc
  hình mà không có đoạn chữ nào cũng là lỗi dữ liệu, cùng dòng lỗi "không có nội dung". Cảnh báo
  bảng/hình của Điều đó vẫn được in.
- Thứ tự đơn vị là thứ tự trong văn bản.

### Đầu ra
Mỗi văn bản ghi ra một file `data/corpus/<id>.jsonl`. Thư mục `data/corpus/` được tạo nếu chưa có.
Mỗi dòng là một object JSON:

| Khóa | Kiểu | Ví dụ |
|---|---|---|
| `document` | str, id văn bản | `"blld-2019"` |
| `chapter` | str, số La Mã lấy **nguyên chữ** từ tiêu đề Chương gần nhất | `"III"`; với Điều 114–115 của ND 145 là `"XI"` |
| `article` | int | `35` |
| `article_title` | str | `"Quyền đơn phương chấm dứt hợp đồng lao động của người lao động"` |
| `clause` | int \| null | `1` |
| `text` | str, không rỗng | `"1. Người lao động có quyền đơn phương …"` |
| `citation` | str | `"Điều 35 khoản 1 Bộ luật Lao động 2019"` |

- `citation` có dạng `Điều <article> khoản <clause> <tên văn bản>`. Khi `clause` là null thì có
  dạng `Điều <article> <tên văn bản>`, ví dụ `"Điều 3 Bộ luật Lao động 2019"`,
  `"Điều 1 Nghị định 145/2020/NĐ-CP"`.
- Định dạng file:
  - UTF-8, không escape tiếng Việt (`ensure_ascii=False`);
  - khóa đúng thứ tự trong bảng trên;
  - mỗi dòng kết thúc bằng `\n`;
  - không có timestamp hay đường dẫn tuyệt đối.

  **Chạy lại trên cùng đầu vào cho ra file giống từng byte.**
- stdout: mỗi văn bản một dòng tóm tắt. Số chương là **số dòng tiêu đề Chương**, kể cả dòng lặp.
  Ví dụ:
  - `blld-2019: 17 chương, 220 điều, 682 đơn vị -> data/corpus/blld-2019.jsonl`
  - `nd-145-2020: 12 chương, 115 điều, 402 đơn vị -> data/corpus/nd-145-2020.jsonl`

### Lỗi dữ liệu đầu vào (exit 2)
Theo quy ước exit code của [spec 001](001-hoi-llm-lan-dau.md): exit 2 là lỗi người dùng tự sửa
được (ở đây là sửa dữ liệu). Exit 1 chỉ dành cho bug của chương trình.

| Lỗi | Ví dụ dòng stderr |
|---|---|
| Thiếu file đầu vào | `Lỗi: blld-2019: không tìm thấy data/raw/blld-2019.docx` |
| Điều đầu tiên không phải Điều 1 | `Lỗi: blld-2019: Điều đầu tiên là Điều 2` |
| Điều không liên tục | `Lỗi: blld-2019: sau Điều 36 là Điều 38` |
| Khoản đầu tiên của một Điều không phải khoản 1 | `Lỗi: blld-2019: Điều 5: khoản đầu tiên là khoản 2` |
| Khoản không liên tục (chỉ tính ngoài trích dẫn) | `Lỗi: blld-2019: Điều 5: sau khoản 2 là khoản 4` |
| Điều không có nội dung | `Lỗi: blld-2019: Điều 7 không có nội dung` |
| Nội dung nằm sau tiêu đề Chương (chưa có Mục) và trước Điều kế tiếp | `Lỗi: blld-2019: Chương II: đoạn nội dung trước Điều đầu tiên: "<40 ký tự đầu>"` |
| Nội dung nằm sau tiêu đề Mục và trước Điều kế tiếp | `Lỗi: blld-2019: Chương II Mục 1: đoạn nội dung trước Điều đầu tiên: "<40 ký tự đầu>"` |
| Trích dẫn mở mà không đóng đến hết thân văn bản | `Lỗi: blld-2019: Điều 12 khoản 1: trích dẫn mở ở đây chưa đóng` |

- **Câu chữ của lỗi "nội dung trước Điều đầu tiên"**:
  - số Chương và số Mục lấy nguyên chữ từ tiêu đề;
  - phần Mục chỉ có khi tiêu đề gần nhất là Mục;
  - `<40 ký tự đầu>` là `text[:40]` của đoạn đã chuẩn hóa, đặt giữa hai dấu `"` (ASCII), không
    thêm dấu ba chấm, kể cả khi đoạn dài hơn 40 ký tự.
- **Cách đếm sau khi đứt số**: lỗi được báo, rồi đếm tiếp từ số vừa gặp. Ví dụ khoản 1, 2, 4, 5
  cho **đúng 1 lỗi** (`sau khoản 2 là khoản 4`). Điều cũng đếm theo cách này.
- Kiểm tra hết **cả hai** văn bản và in **mọi** lỗi, mỗi lỗi một dòng. Không dừng ở lỗi đầu tiên.
- Có lỗi thì **không ghi file nào**, kể cả file của văn bản không có lỗi. File cũ trong
  `data/corpus/` giữ nguyên.

### Cảnh báo (stderr, vẫn exit 0)
Phần chưa hỗ trợ thì cảnh báo, không bỏ qua im lặng. Mỗi cảnh báo một dòng, có vị trí. Vị trí là
Điều/khoản đang chứa block. Nếu block nằm trong phần dẫn đầu thì chỉ ghi `Điều N`.

| Trường hợp | Dòng stderr |
|---|---|
| Bảng trong thân văn bản (không đưa vào `text`) | `Cảnh báo: nd-145-2020: Điều 55 khoản 1: bỏ qua 1 bảng (chưa hỗ trợ)` |
| Hình trong thân văn bản (không đưa vào `text`) | `Cảnh báo: nd-145-2020: Điều 56 khoản 1: bỏ qua 1 hình (chưa hỗ trợ)` |
| Đoạn có đánh số tự động thật | `Cảnh báo: <id>: Điều N khoản K: đoạn có số tự động, số không được giữ` |
| Chương lặp (số La Mã đã xuất hiện trước đó) | `Cảnh báo: nd-145-2020: Chương XI xuất hiện lần 2 (trước Điều 114)` |
| Phần mở đầu bị bỏ | `Cảnh báo: nd-145-2020: bỏ qua phần mở đầu: 9 đoạn, 1 bảng` |
| Phụ lục bị bỏ | `Cảnh báo: nd-145-2020: bỏ qua phụ lục: 502 đoạn, 39 bảng` |

Cảnh báo phần mở đầu và phụ lục chỉ in khi phần đó có ít nhất 1 đoạn hoặc 1 bảng. Với BLLĐ,
dòng cảnh báo phần mở đầu là `Cảnh báo: blld-2019: bỏ qua phần mở đầu: 1 đoạn, 0 bảng`.

### Giới hạn đã biết
- Lời kết và chữ ký sau khoản cuối của BLLĐ (2 đoạn sau Điều 220 khoản 3) bị nối vào khoản 3.
  Chấp nhận ở spec này.
- ND 145: khối "Nơi nhận"/chữ ký sau Điều 115 là một bảng. Nó bị bỏ kèm cảnh báo "bỏ qua 1 bảng"
  ở Điều 115, dù không phải bảng nội dung. Chấp nhận ở spec này.
- Lỗi chính tả và rác do OCR (`Điêu`, `HỢP ĐÔNG`, `TT“ TT…`) giữ nguyên trong `text`.

## Tiêu chí chấp nhận
Test so khớp **nguyên dòng** stderr với các mẫu trong bảng Lỗi và bảng Cảnh báo.

Trên dữ liệu thật (`data/raw/`, main c0d878c):

- [ ] BLLĐ: đúng 17 Chương I–XVII, 220 Điều liên tục 1–220, 682 đơn vị, không có lỗi, exit 0.
- [ ] BLLĐ Điều 219 ra đúng 2 đơn vị (khoản 1, khoản 2). Các dòng `“Điều 54.`, `“Điều 55.`,
      `“Điều 32.` và `1a.` nằm trong `text` của khoản chứa chúng.
- [ ] ND 145: 115 Điều liên tục 1–115, 402 đơn vị, exit 0. `chapter` của Điều 114 và 115 là `"XI"`.
- [ ] Cảnh báo của ND 145 đúng bằng 10 dòng, theo thứ tự xuất hiện: phần mở đầu; 2 bảng ở Điều 55
      (khoản 1, khoản 2); 4 hình ở Điều 56–57 (khoản 1, khoản 2 của mỗi Điều); `Chương XI` lặp;
      bảng ở Điều 115; phụ lục. Cảnh báo của BLLĐ chỉ có 1 dòng phần mở đầu.
- [ ] Chạy `lla corpus build` hai lần: hai file `.jsonl` giống nhau từng byte (so bằng hash).

Bằng `Block` giả (không cần file docx), mỗi ý một test:

- [ ] `theo Điều 35` nằm giữa câu không tạo Điều mới.
- [ ] Đoạn bắt đầu bằng `Điều 31 của Bộ luật này;` (không có dấu chấm sau số) là nội dung.
- [ ] Đoạn `Chương trình an toàn, vệ sinh lao động …` nằm giữa một Điều là nội dung của Điều đó.
- [ ] Đoạn `Chương II của Bộ luật này quy định …` (tên không viết hoa toàn bộ) là nội dung. Đoạn
      `Mục 2 - NGƯỜI LAO ĐỘNG CAO TUỔI` là tiêu đề Mục.
- [ ] Đoạn `Chương I` theo sau là `Điều 1. …`: Điều 1 vẫn được nhận, Chương I không có tên. Ca
      tương tự với `Mục 1` theo sau là `Mục 2 …` hoặc `Chương II`.
- [ ] Đoạn nội dung nằm giữa tiêu đề Mục (đã có tên) và Điều kế tiếp: exit 2, đúng dòng lỗi mẫu
      "Chương … Mục …", và đoạn đó không bị nối vào Điều trước.
- [ ] Đoạn `Chương III`, theo sau là
      `Người lao động có quyền đơn phương chấm dứt hợp đồng lao động.` (không viết hoa toàn bộ),
      rồi đến `Điều …`. Kết quả: exit 2, đúng dòng lỗi
      `Lỗi: <id>: Chương III: đoạn nội dung trước Điều đầu tiên: "Người lao động có quyền đơn phương chấm "`.
      Chuỗi trong ngoặc là `text[:40]` và có dấu cách ở cuối. Đoạn đó không bị nhận làm tên chương.
- [ ] Một trích dẫn kéo dài nhiều đoạn, gồm `“Điều 54. …`, `1. …`, `2. …`, `1a. …` và kết thúc
      bằng `…”.`, nằm trong khoản 1. Kết quả: đúng 1 đơn vị khoản 1 bao trọn trích dẫn, khoản kế
      tiếp ngoài trích dẫn là khoản 2, không có lỗi.
- [ ] Đoạn `… TT“ TT …` (`“` giữa đoạn) không mở trích dẫn, và khoản kế tiếp vẫn được nhận.
- [ ] Trích dẫn không đóng: exit 2, có dòng lỗi kèm vị trí.
- [ ] Điều 1, 2, 4, 5: đúng 1 lỗi `sau Điều 2 là Điều 4`. Khoản 1, 2, 4, 5: đúng 1 lỗi
      `sau khoản 2 là khoản 4`.
- [ ] Điều đầu tiên là Điều 2: lỗi. Một Điều có phần dẫn đầu rồi đến khoản `2.`: lỗi "khoản đầu
      tiên là khoản 2".
- [ ] Điều chỉ có tiêu đề (đoạn kế tiếp là `Điều` khác): lỗi "không có nội dung".
- [ ] Điều có tiêu đề, rồi một block bảng, rồi `Điều` kế tiếp: exit 2, lỗi "không có nội dung",
      và vẫn có cảnh báo "bỏ qua 1 bảng" ở Điều đó.
- [ ] Hai lỗi ở hai Điều khác nhau thì cả hai đều được in. Có lỗi thì không file nào được ghi.
- [ ] Bảng, hình, đoạn có số tự động: có cảnh báo kèm vị trí, và không có trong `text`.
- [ ] Đầu vào là `unicodedata.normalize("NFD", "Điều 1. Phạm vi điều chỉnh")`: vẫn nhận ra Điều 1,
      và `article_title` ra ở dạng NFC.
- [ ] `2.\tHợp đồng` và `2.Hợp đồng` đều là khoản 2. `1.000.000 đồng` ở đầu đoạn không phải khoản.
- [ ] Đoạn `Mục 1` và đoạn tên mục ngay sau nó không có trong `text`.
- [ ] Phần dẫn đầu có chữ ra đơn vị `clause: null`, với `citation` dạng `Điều N <tên văn bản>`.

Lệnh và ranh giới:

- [ ] `main(["corpus", "build"], env={}, ask=<hàm luôn raise>)` trả exit 0 trên dữ liệu thật. Điều
      này chứng tỏ lệnh không đọc `GEMINI_API_KEY` và không gọi LLM.
- [ ] Thiếu file đầu vào: test dùng `monkeypatch.chdir(tmp_path)` (thư mục không có `data/raw/`),
      kết quả là exit 2 và một dòng lỗi cho **mỗi** file thiếu.
- [ ] Module bộ tách không import `docx`, `lxml`, `zipfile` hay `xml` (kể cả module con như
      `xml.etree`). Kiểm tra bằng test đọc AST của module.

## Chia PR
Mỗi PR dưới 300 dòng diff, một mục đích. ADR 002 đã được chốt trước PR (a).

1. **(a)** `read_docx` + thêm dependency `python-docx`. Test trên file thật:
   - ND 145 cho đúng 1546 block đoạn (chỉ tính `w:p` là con trực tiếp của `w:body`, không tính
     đoạn trong ô bảng), 43 block bảng, 4 block hình;
   - bảng đầu tiên nằm sau `Điều 55.` và trước `Điều 56.`;
   - một test bắt thay đổi của API nội bộ: dựng một đoạn có `numPr` (`numId` khác 0), và khẳng
     định `read_docx` đánh dấu được nó.
2. **(b)** Bộ tách: `list[Block]` → đơn vị + lỗi + cảnh báo. Test hoàn toàn bằng `Block` giả.
3. **(c)** Lệnh `lla corpus build`:
   - rẽ nhánh `main()` theo `args.command`;
   - ghi JSONL, exit code, stderr;
   - test trên dữ liệu thật và các tiêu chí "Lệnh và ranh giới";
   - kèm gitignore `data/corpus/` nếu Câu hỏi mở 3 được chốt như khuyến nghị.

## Không làm trong spec này
- Embedding, tìm kiếm, crawler, kiểm tra hiệu lực văn bản.
- File `.doc`, `.pdf`, hay định dạng khác `.docx`.
- Sửa lỗi OCR trong code.
- Đọc nội dung bảng và hình (chỉ cảnh báo).
- Phụ lục và mẫu biểu.
- Trường Mục và tên Chương trong đầu ra.
- Tách Điểm thành đơn vị riêng, hay kiểm tra thứ tự Điểm.
- Tham số dòng lệnh (chọn văn bản, đổi thư mục).

## Câu hỏi mở
1. **Đơn vị chunk.** Spec này lưu ở **mức Khoản**; phần dẫn đầu là `clause: null`. Đơn vị mức
   Khoản gộp lại được thành Điều, còn chiều ngược lại thì không. Việc chọn chunk theo Điều hay
   theo Khoản cho RAG dời sang **spec 004**, đo bằng recall@k. Độ dài trong "Số liệu làm căn cứ"
   chỉ để tham khảo.
2. **Điểm a/b/c**: **đã chốt**. Giữ trong `text` của khoản, không tách và không kiểm tra thứ tự.
   Lý do: RAG ở giai đoạn này chưa cần mức Điểm, và BLLĐ còn ít nhất 16 nhãn điểm sai do OCR.
3. **`data/corpus/` có commit không.** Khuyến nghị: đưa vào `.gitignore`, vì tạo lại được bằng một
   lệnh và giống nhau từng byte. Việc sửa `.gitignore` làm trong PR (c).
4. **Thư viện đọc docx**: **đã chốt** `python-docx`, theo
   [ADR 002](../decisions/002-thu-vien-doc-docx.md).

## Đề xuất
(Claude Code ghi vào đây, không tự làm)

- Thêm trường `section` (Mục) và `chapter_title` vào đầu ra, để làm ngữ cảnh khi embed.
- Khi embed (spec sau), cân nhắc ghép `article_title` vào trước `text`. Nhiều khoản ngắn (min 11
  ký tự) gần như vô nghĩa nếu đứng một mình.
- Cập nhật ghi chú trong `data/raw/SOURCES.md`: hai đoạn "đánh số tự động" của ND 145 thực ra có
  `numId=0` (tắt đánh số), rỗng, nằm trong Phụ lục, và file không có `numbering.xml`.
- Tiêu chí byte-identical mạnh hơn: chạy hai lần trong hai tiến trình với `PYTHONHASHSEED` khác
  nhau, hoặc so với hash cố định ghi trong test (phản biện D5).
- Tiêu chí "không có Điều nào lấy từ Phụ lục" đã bỏ, vì nó trùng với "115 Điều liên tục":
  `Điều 1.` trong phụ lục sẽ gây lỗi đứt số. Có thể thêm lại thành test riêng nếu cần thông báo
  rõ hơn (phản biện D6).
- Vị trí cảnh báo cho bảng/hình nằm ngoài Điều (giữa tiêu đề Chương và Điều đầu tiên) hoặc nằm
  trong trích dẫn hiện chưa được định nghĩa. Dữ liệu hiện tại không có ca này (phản biện C8).
- Rủi ro: nếu trong một trích dẫn có cặp `“…”` lồng nhau, thì `”` bên trong sẽ đóng trích dẫn
  sớm. Dữ liệu hiện tại không có ca này.
- Câu "bảng đầu tiên nằm sau `Điều 55.` và trước `Điều 56.`" (Chia PR, mục (a)) nên viết rõ:
  bảng đầu tiên xuất hiện **sau** đoạn `Điều 55.` nằm trước `Điều 56.`. ND 145 còn 1 bảng ở
  phần mở đầu, nên bảng đầu tiên của cả file không nằm trong Điều 55. Test PR (a) kiểm theo
  cách hiểu này.
- Tiêu chí "Bảng, hình, đoạn có số tự động: … không có trong `text`" nên viết lại: đoạn có số tự
  động **giữ chữ** trong `text`, chỉ mất số, kèm cảnh báo (đã chốt ở PR b1).
- Bảng/hình nằm ngoài Điều (sau tiêu đề Chương/Mục, trước Điều kế tiếp): vị trí cảnh báo là
  `Chương N` hoặc `Chương N Mục M`, giống câu chữ lỗi "nội dung trước Điều đầu tiên".
- Bảng/hình nằm trong trích dẫn: vị trí cảnh báo là khoản đang chứa trích dẫn, hoặc `Điều N` nếu
  trích dẫn nằm trong phần dẫn đầu.
- `Chương` lặp mà sau đó không còn Điều nào: dòng cảnh báo bỏ phần `(trước Điều N)`.
- Đoạn mở đầu bằng `“` nằm ngoài Điều: chỉ báo lỗi "nội dung trước Điều đầu tiên", không mở trích
  dẫn.
- Hình ở phần mở đầu và phụ lục không được đếm. Dòng cảnh báo "bỏ qua …" chỉ đếm đoạn và bảng.
- Văn bản không có Chương nào (hoặc không có Điều nào) hiện ra 0 đơn vị, exit 0, không có lỗi. Đề
  nghị coi ca này là lỗi dữ liệu.
- File đầu vào không phải docx thật (ví dụ `.doc` đổi đuôi, đã gặp với `nd-145-2020` ngày
  2026-12-04) hiện ra traceback và exit 1. Đề nghị: `read_docx` đổi exception của python-docx
  thành lỗi riêng của dự án, lệnh báo
  `Lỗi: <id>: data/raw/<id>.docx không phải file .docx (hãy Save As .docx)` và exit 2.
