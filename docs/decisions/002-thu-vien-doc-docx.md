# ADR 002: Thư viện đọc docx cho kho văn bản luật

- Trạng thái: Đã chấp nhận (chủ repo chốt, Câu hỏi mở 4 của spec 002)
- Ngày: 2026-12-04
- Liên quan: [spec 002](../specs/002-kho-van-ban-luat.md)

## Bối cảnh

Spec 002 đọc hai file `.docx` trong `data/raw/` rồi tách thành Chương/Điều/Khoản. Bộ tách không
import thư viện docx. Nó chỉ nhận một danh sách `Block` (đoạn văn bản, bảng, hình) theo đúng thứ
tự trong văn bản, do một hàm `read_docx(path)` của mình trả về. ADR này chọn thư viện đặt sau
hàm đó.

Đặc điểm của dữ liệu thật (đo ngày 2026-12-04, main c0d878c). "Đoạn" là `w:p` còn chữ sau khi
chuẩn hóa, như định nghĩa trong spec 002:

- `nd-145-2020.docx`:
  - 43 bảng (toàn file):
    - 2 bảng công thức nằm giữa các khoản của Điều 55;
    - 1 bảng sau Điều 115, thực chất là khối "Nơi nhận"/chữ ký, không phải bảng nội dung;
    - còn lại thuộc phần mở đầu và Phụ lục.
  - 4 hình công thức ở Điều 56–57.
  - Đoạn có tab: 651 trên toàn file, 445 trong thân văn bản. Chỉ đếm `w:tab` nằm trong `w:r`.
  - 179 khoản trong thân văn bản có tab sau số khoản (`2.\tHợp đồng…`).
  - Hai đoạn có `numPr`, nhưng cả hai đều dùng `numId=0` (nghĩa là *tắt* đánh số), đều rỗng và nằm
    trong Phụ lục. File **không có** `word/numbering.xml`. Nói cách khác, file này không có số tự
    động nào thật sự hiển thị.
- `blld-2019.docx`: không có bảng, không có hình, không có `numPr`.

Vì vậy tiêu chí "giữ số tự động" ở đây chủ yếu là: thư viện **không crash và không bịa số** khi
gặp `numId=0` mà không có `numbering.xml`.

Tài liệu được tra ngày 2026-12-04:

- Context7 `/python-openxml/python-docx`: mã nguồn (`blkcntnr.py`, `oxml/document.py`, `document.py`).
- Context7 `/shayhill/docx2python`: mã nguồn (`bullets_and_numbering.py`, `docx_text.py`).
- Context7 `/mwilliamson/python-mammoth`: README và danh mục cảnh báo (`_autodocs/errors.md`).
- PyPI JSON API (`https://pypi.org/pypi/<tên>/json`): phiên bản, ngày phát hành, dependency khai báo.

## Cách kiểm chứng

Mỗi thư viện được chạy trong một môi trường tạm **riêng**, không đụng `pyproject.toml` hay `uv.lock`:

    uv run --isolated --no-project --python 3.14 --with <thư viện> python -I check_docx_libs.py <thư viện> <file.docx>

Script (đặt ngoài repo) làm các việc sau:

- Đọc file bằng thư viện.
- Đếm đoạn, bảng, hình.
- Xem bảng đầu tiên sau `Điều 55.` có nằm trước `Điều 56.` không. Đây là cách kiểm tra thứ tự.
- So chữ của từng đoạn với một bản đọc thẳng XML bằng `zipfile` + `ElementTree`, có tính
  `w:tab` → `\t` và `w:br` → `\n`.
- Đo kích thước cây dependency thật bằng `importlib.metadata`, trong môi trường riêng nên chỉ
  có thư viện đó và các dependency của nó.

Lưu ý về cách chạy: lần chạy đầu không có `--isolated`, nên uv dùng `.venv` của project làm nền và
số đo dependency bị lẫn `httpx`, `pytest`… Các số dưới đây là của lần chạy lại có `--isolated`.

## Kết quả trên `nd-145-2020.docx`

| | python-docx 1.2.0 | docx2python 3.7.2 | mammoth 1.13.0 |
|---|---|---|---|
| Lỗi / exception | Không | Không | Không |
| Đoạn có chữ (bản stdlib: 1546) | 1546, **chữ trùng khớp 100%** | 1552: thư viện chèn chuỗi `----Image alt text---->…` vào chữ. So theo chỉ số đoạn thì có 1041 đoạn khác, nhưng đó là **lệch dây chuyền** từ chỗ chèn đầu tiên, không phải 1041 đoạn sai chữ | 1546; 1 đoạn khác (`w:br` thành `<br />`) |
| Bảng (stdlib: 43) | 43 | 43, nhưng phải đoán: thư viện gói cả đoạn thường thành "bảng" lồng nhau | 43 (`<table>` trong HTML) |
| Bảng nằm đúng trong Điều 55 | Có (`Document.iter_inner_content()`) | Có | Có |
| Hình | 4, qua API công khai `Run.iter_inner_content()` → `Drawing` | 5 (có đếm cả hình ngoài thân văn bản) | 4 (`<img>` data URI) |
| Hai đoạn `numId=0` | Chữ rỗng, không bịa số | Không sinh số | Không sinh `<ol>/<li>` |
| Thông báo của thư viện | 0 | 0 | 19 thông báo, ví dụ `Unrecognised paragraph style: Tiêu đề #1 (Style ID: Tiu11)`: nhiễu, do style của phần mềm OCR |
| Thời gian | 0.32 s | 3.42 s | 2.94 s |

Trên `blld-2019.docx` cả ba đều chạy được, không lỗi. Thời gian: python-docx 0.15 s,
docx2python 0.25 s, mammoth 0.53 s. python-docx và docx2python cho chữ trùng 100% với bản stdlib.
Với mammoth có 11 đoạn khác, nhưng nguyên nhân là phía mình: phải tự gỡ HTML (`&quot;`, `&gt;`,
`<strong>`) thì mới lấy lại được chữ.

## So sánh theo tiêu chí

| Tiêu chí | python-docx | docx2python | mammoth |
|---|---|---|---|
| 1. Giữ số tự động | Không tự dựng số. Đoạn có numPr thật sẽ **mất số**, nhưng phát hiện được (xem "Hệ quả") | Tự đếm theo `(numId, ilvl)` và tự định dạng thành `1)\t`, **không** theo `lvlText` của Word (theo `get_par_number`, `get_bullet`). Khoản `1.` có thể thành `1)` | Chuyển thành `<ol><li>`; số chỉ ngầm hiểu, không có trong chữ |
| 2. Đọc bảng, giữ thứ tự | `iter_inner_content()` trả `Paragraph \| Table` theo thứ tự văn bản. Lưu ý: `doc.paragraphs` và `doc.tables` là **hai danh sách tách rời**, dùng chúng là mất thứ tự | Có thứ tự, nhưng mọi thứ là list lồng 4 cấp `[bảng][hàng][ô][đoạn]`; đoạn thường cũng nằm trong "bảng giả" | Có thứ tự, nhưng ở dạng HTML; phải parse HTML ngược lại |
| 3. Độ nặng dependency | 3 gói (`python-docx`, `lxml`, `typing_extensions`), ~13 MB, phần lớn là `lxml` (C extension) | 4 gói (thêm `paragraphs`), ~12 MB, cũng có `lxml` | 2 gói (`mammoth`, `cobble`), ~0.2 MB, thuần Python |
| 4. Mức bảo trì | 1.2.0 ngày 2025-06-16; 38 bản trên PyPI (37 bản có file tải về); dự án lâu đời | 3.7.2 ngày 2026-10-28; 50 bản; ra bản đều | 1.13.0 ngày 2026-09-26; 86 bản; ra bản đều |
| 5. Phát hiện hình | API công khai `Drawing`, đúng vị trí trong đoạn | Có, nhưng bằng chuỗi chèn vào chữ, phải lọc ra | `<img>` trong HTML |

Số "~13 MB / ~12 MB / ~0.2 MB" là tổng kích thước file đã cài trong môi trường riêng, đo bằng
`importlib.metadata`. Đây là dung lượng đĩa, không phải thời gian import.

## Quyết định

Dùng **python-docx**. Ba lý do, theo thứ tự quan trọng:

1. Hình dạng đầu ra khớp nhất với `Block`. `iter_inner_content()` cho đúng chuỗi "đoạn, bảng,
   đoạn…" mà bộ tách cần, và chữ của đoạn trùng 100% với XML gốc. Hai thư viện kia buộc phải có
   thêm một bước dịch ngược: gỡ chuỗi chèn và "bảng giả" (docx2python), hoặc parse HTML
   (mammoth). Bước dịch ngược đó là chỗ dễ sinh lỗi.
2. Không bịa số. Với văn bản luật, một khoản `1.` bị đổi thành `1)` (docx2python) sẽ làm hỏng
   nhận diện Khoản mà không báo gì. python-docx bỏ hẳn số, nhưng việc "bỏ" đó phát hiện được
   để cảnh báo.
3. Nhanh nhất trên cả hai file. Lý do này yếu, vì 3 giây cho 2 file không phải vấn đề.

Điểm yếu cần nói rõ:

- Nặng hơn mammoth khoảng 60 lần về dung lượng, vì kéo theo `lxml`.
- Bản phát hành gần nhất đã cách đây khoảng 18 tháng.

Nếu sau này ưu tiên "nhẹ nhất", mammoth là phương án hợp lý thứ hai, với chi phí là một bước
parse HTML.

## Ranh giới adapter

- Chỉ một module (ví dụ `docx_reader.py`) được `import docx`. Module này trả `list[Block]`.
- Bộ tách Chương/Điều/Khoản chỉ biết `Block`. Spec 002 có tiêu chí kiểm tra điều này bằng AST.
- Phần phải chạm XML nội bộ (đọc `numPr`, xem mục Hệ quả) cũng nằm trong module này.

**Đổi thư viện = viết lại module đọc docx, không đụng bộ tách.**

## Hệ quả

- Thêm 1 dependency runtime (`python-docx`, kéo theo `lxml`). Phải hỏi chủ repo trước khi `uv add`.
- python-docx không có API công khai cho đánh số. Để cảnh báo "đoạn có số tự động chưa hỗ trợ",
  adapter phải đọc `paragraph._p.pPr.numPr` (thuộc tính nội bộ). Chấp nhận được vì chỉ nằm trong
  adapter. Đoạn có `numId=0` coi như không đánh số.
- Để biết khi thuộc tính nội bộ đó đổi tên ở bản python-docx sau, PR (a) có một test riêng: dựng
  một đoạn có `numPr` (`numId` khác 0) và khẳng định `read_docx` đánh dấu được nó. Nếu API đổi, test
  này fail thay vì cảnh báo bị mất mà không ai biết.
- Chữ của đoạn có `\t` (tab sau số khoản ở ND 145). Spec 002 thu gọn mọi khoảng trắng liên tiếp
  thành một dấu cách, nên bộ tách không phải xử lý tab.

## Phương án khác đã xét

**Thư viện chuẩn: `zipfile` + `xml.etree.ElementTree`.** Không thêm dependency nào. Chính phần
đo dữ liệu cho spec 002 đã dùng cách này. Bị loại vì:

- phải tự biết OOXML: `w:t`, `w:tab`, `w:br`, `w:cr`, `w:drawing`, `w:pict`, `numPr`, nội dung
  bên trong `w:ins`/`w:sdt`… Bỏ sót một thẻ là mất chữ mà không báo gì. Khi đo dữ liệu cho spec
  002, mình đã mắc lỗi này hai lần:
  - lần đầu bỏ quên `w:tab`, nên tưởng ND 145 viết `2.Hợp đồng`, trong khi file thật là
    `2.\tHợp đồng`;
  - lần sau đếm *mọi* `w:tab`, kể cả điểm dừng tab trong `w:pPr/w:tabs` (định dạng đoạn, không
    phải chữ), nên ra con số đoạn có tab sai. Phiên phản biện phát hiện ra lỗi này;
- phần code đó là code tự bảo trì, trong khi việc của spec 002 là tách cấu trúc luật, không phải
  viết bộ đọc docx.

Nếu sau này cần bỏ `lxml` mà vẫn giữ ranh giới `Block`, đây là phương án dự phòng, và chỉ module
đọc docx phải thay đổi.

## Khi nào xem lại

Viết ADR mới nếu:

- văn bản mới có Khoản/Điểm dùng đánh số tự động thật (`numId` khác 0). Khi đó cần thư viện
  dựng được số theo `lvlText`, hoặc phải tự dựng;
- cần đọc nội dung bảng (spec 002 chỉ cảnh báo, chưa đọc);
- python-docx không ra bản mới hỗ trợ một phiên bản Python mà project chuyển sang.
