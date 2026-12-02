# 001b: Ổn định lời gọi Gemini

## Vì sao cần
Chạy thật spec 001 (Buổi 3, 2026-11-27) cho thấy `lla ask` với cấu hình mặc định không
dùng được: model mặc định quá tải, timeout bị retry gây chờ lâu và có thể tính phí nhiều
lần, 429 bị retry dồn dập, và lỗi thanh toán/khu vực bị báo nhầm là bug của chương trình.
Spec này chỉ sửa các điểm đó; mọi hành vi khác giữ nguyên như spec 001.

## Số liệu làm căn cứ (docs/LEARNING_LOG.md, Buổi 3)
- `gemini-3.8-flash`: 503 ("high demand") xen lẫn timeout 30s ở 6/6 lần chạy (15:00–16:12),
  mỗi lần mất 69–109s, exit 3. Ví dụ 2 và câu "thử việc": 429 ba lần rồi 503 hoặc timeout.
- `gemini-3.6-flash`: thành công mọi lần; ví dụ 1 mất 8.8s / 23.2s / 15.5s, khoảng
  900–1050 token suy nghĩ mỗi lần, không lần nào `MAX_TOKENS`.
- Các timeout ngày 27/11 xảy ra khi 3.8 đang quá tải (xen giữa các lần 503), **không phải**
  do câu hỏi tự nó cần suy nghĩ lâu: cùng câu hỏi đó, 3.6 trả lời trong ≤ 23.2s.
- 429 do chính mình gây ra: chạy dồn dập, mỗi lệnh thử tối đa 4 lần.
- Giới hạn của số liệu: một buổi chiều, mẫu nhỏ. Không kết luận 3.8 luôn quá tải.

## Cách đếm
Trong spec này: **lần thử** là mỗi lần gửi request, tối đa 4; **lần thử lại** là lần thử thứ
2 trở đi, tối đa 3. Giống spec 001.

## Thay đổi so với spec 001
| Mục trong 001 | 001 nói | 001b đổi thành |
|---|---|---|
| Model mặc định | Câu hỏi mở 2; code dùng `gemini-3.8-flash` | `gemini-3.6-flash` (D1) |
| Timeout | 30s cho mỗi lần thử (thực tế httpx áp cho từng pha) | connect/write/pool 10s, read 60s (D2) |
| Retry lỗi transport | mọi timeout và lỗi kết nối thuộc "Lỗi tạm thời", retry | chỉ retry `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`, `ProxyError`; `UnsupportedProtocol`, `LocalProtocolError` dừng, exit 1; `ReadTimeout` và mọi lỗi transport khác dừng, exit 3 (D3, D7) |
| Mẫu `<lý do>` của timeout trong dòng log và trong `<lỗi cuối>` | `hết thời gian chờ 30s` | `hết thời gian kết nối 10s` (cho cả connect, write, pool) |
| Thinking | mặc định của model | giữ nguyên mặc định, không gửi tham số thinking (D4) |
| Chờ giữa các lần thử | 1, 2, 4s cố định, không dùng `Retry-After` | riêng 429: chờ theo server đề xuất, trần 30s mỗi lần, vượt trần thì dừng (D5, D9) |
| Thông báo cuối của 429 | như mọi lỗi tạm thời | thêm gợi ý kiểm tra hạn mức và thanh toán (D10) |
| 402, `FAILED_PRECONDITION` | nhóm "Request không hợp lệ", exit 1 | nhóm mới "Thanh toán hoặc khu vực", exit 2 kèm gợi ý; `FAILED_PRECONDITION` đi kèm mọi mã không retry được (D6, D8) |
| Bảng lỗi | 10 nhóm | thêm 4 nhóm, đổi nhóm "Lỗi tạm thời" và "Ngoài dự kiến" (xem "Nhóm lỗi thêm và đổi") |

Những gì không có trong bảng giữ nguyên như spec 001: ý nghĩa exit code, che key, cắt chuỗi,
schema, đầu ra JSON, tối đa 4 lần thử (3 lần thử lại), dạng dòng
`Đang thử lại (n/3) sau Xs: <lý do>` (chỉ `<lý do>` của timeout đổi như bảng trên), gợi ý của
401, 403, 404 (trừ khi lỗi có `FAILED_PRECONDITION`, xem D8).

## Quyết định đã chốt (chủ repo, 2026-11-27; cập nhật sau phản biện vòng 2)
| # | Câu hỏi | Đã chốt | Lý do |
|---|---|---|---|
| D1 | Model mặc định | `gemini-3.6-flash` | 3.6 thành công mọi lần, 3.8 lỗi 6/6. Mặc định phải chạy được ngay; ai muốn 3.8 thì đặt `GEMINI_MODEL`. Phụ thuộc P1 |
| D2 | Timeout | connect 10s, read 60s; write và pool dùng 10s như connect. Read 60s nghĩa là **60s không nhận được byte nào**, không phải tổng thời gian một lần thử | read 60s gấp ~2.5 lần lần chậm nhất đo được (23.2s) mà vẫn có trần |
| D3 | Retry timeout read | Không retry | Tránh lặp lại một lần chờ dài và bị tính phí lại. Timeout ngày 27/11 là do 3.8 quá tải, không phải do câu hỏi lâu, nên khi đã đổi model mặc định thì timeout read là ca hiếm |
| D4 | Mức thinking | Giữ mặc định | 3.6 mặc định đã xong trong ≤ 23.2s. Hạ thinking có thể làm câu trả lời luật bỏ sót nhánh, mà chưa có eval để đo. Xem lại khi có eval |
| D5 | 429 | Chờ theo server đề xuất, trần 30s mỗi lần; vượt trần thì dừng | Hạn mức theo phút thường hồi trong vòng 1 phút; đề xuất lâu hơn thì người dùng tự chạy lại tốt hơn là treo lệnh. Phần chờ của 429 tối đa tổng 90s (3 × 30s); chủ repo chấp nhận |
| D6 | Gợi ý cho 402 / `FAILED_PRECONDITION` | "Kiểm tra thanh toán (billing) và khu vực của tài khoản Gemini." | Đây là việc người dùng tự sửa được trong tài khoản, hợp nghĩa exit 2 |
| D7 | Lỗi transport nào được retry | Chia theo "request đã rời máy chưa". Retry: `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`, `ProxyError`. Dừng, exit 1: `UnsupportedProtocol`, `LocalProtocolError`. Dừng, exit 3: `ReadTimeout` (nhóm riêng), `ReadError`, `RemoteProtocolError`, `CloseError` và mọi `TransportError` khác | Nhóm retry: request chưa tới Gemini hoặc chưa gửi xong, server chưa xử lý nên chưa tính phí. Nhóm exit 1: request chưa rời máy vì chương trình tự tạo request sai; thử lại cũng lỗi y hệt. Nhóm exit 3: request có thể đã tới server và đã bị tính phí. Lỗi transport chưa biết mặc định vào nhóm exit 3 vì không retry là an toàn về phí. 5xx vẫn retry vì đó là server nói rõ hãy thử lại |
| D8 | Thứ tự phân loại | mã retry được → 400 `API_KEY_INVALID` → thanh toán hoặc khu vực (402, hoặc `FAILED_PRECONDITION` với bất kỳ mã không retry được) → 401/403/404 → 5xx khác (exit 3) → còn lại (exit 1) | Mã retry được là server nói rõ hãy thử lại, nên thắng mọi `status`. `API_KEY_INVALID` cụ thể hơn `status` nên đứng trước. `FAILED_PRECONDITION` được nhận theo `status`, không theo mã HTTP, nên phân loại không phụ thuộc P3. Chấp nhận rủi ro: một bug hiếm của chương trình mà Gemini báo `FAILED_PRECONDITION` sẽ bị báo nhầm là lỗi thanh toán (exit 2 thay vì 1), và 401/403/404 kèm `FAILED_PRECONDITION` nhận gợi ý D6 thay cho gợi ý của 001 |
| D9 | Nguồn thời gian chờ 429 | Lấy giá trị **đọc được** đầu tiên theo thứ tự: `retryDelay` trong `error.details` → header `Retry-After` → ô 1/2/4 | `retryDelay` là định dạng riêng của Google API, nằm cùng chỗ với `message` và `reason` mà chương trình đã đọc. Một nguồn hỏng không làm mất nguồn sau |
| D10 | Gợi ý cho 429 | Mọi thông báo cuối cùng có lỗi cuối là 429 thêm "Nếu lỗi kéo dài, kiểm tra hạn mức và thanh toán của tài khoản Gemini." Vẫn exit 3 | 429 có thể là hạn mức theo ngày hoặc hạn mức 0 khi chưa bật thanh toán; người dùng cần biết hướng tự kiểm tra, nhưng phân loại theo loại hạn mức nằm ngoài spec này |
| D11 | Thời gian chạy xấu nhất | 4 × (pool 10 + connect 10 + write 10 + read 60) + 3 lần chờ ≤ 30s = 450s ≈ 7,5 phút; chủ repo chấp nhận | Một lần thử có thể tốn gần trọn pool, connect, write, chờ gần 60s rồi nhận 503, và 503 vẫn được retry. Chờ của 429 thay giá trị ô 1/2/4, không cộng thêm, nên mỗi lần chờ tối đa 30s. Con số giả định server không gửi byte nhỏ giọt; hạn chót tổng nằm ở "Không làm" |

## Hành vi mong muốn

**Nguyên tắc chung: Chỉ retry khi request chưa tới server, hoặc khi server nói rõ hãy thử lại.**

Mọi con số xuất hiện trong thông báo (số giây timeout, trần 30s, số lần thử) lấy từ hằng số
trong code, không gõ cứng trong chuỗi.

### 1. Model mặc định
`GEMINI_MODEL` rỗng, chỉ có khoảng trắng hoặc không đặt thì dùng `gemini-3.6-flash`.
`GEMINI_MODEL` vẫn ghi đè được như cũ. Không tự chuyển sang model khác khi lỗi.

### 2. Timeout theo pha
Client thật dựng bằng `httpx.Timeout` với connect 10s, read 60s, write 10s, pool 10s, qua một
hàm `make_timeout()` để test được. Read 60s nghĩa là 60s không nhận được byte nào (D2).

### 3. Lỗi transport nào được retry
Lỗi transport chia theo "request đã rời máy chưa" (D7):
- `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`, `ProxyError`:
  request chưa tới Gemini (hoặc chưa gửi xong), server chưa xử lý nên chưa bị tính phí. Retry
  như cũ (1, 2, 4s).
- `UnsupportedProtocol`, `LocalProtocolError`: request chưa rời máy vì chương trình tạo request
  sai. Nhóm "Ngoài dự kiến" của 001 (lỗi chương trình). Dừng ngay ở bất kỳ lần thử nào, exit 1.
- `ReadTimeout`: nhóm "Hết thời gian chờ trả lời". Dừng ngay ở bất kỳ lần thử nào, exit 3.
- `ReadError`, `RemoteProtocolError`, `CloseError` và **mọi** `httpx.TransportError` khác không
  có tên ở trên (mặc định): nhóm "Mất kết nối khi đang chờ trả lời". Dừng ngay ở bất kỳ lần thử
  nào, exit 3.
- Mẫu `<lý do>` trong dòng log và trong `<lỗi cuối>`:
  - `ConnectTimeout`, `WriteTimeout`, `PoolTimeout`: `hết thời gian kết nối 10s`
  - `ConnectError`, `WriteError`, `ProxyError`: `lỗi kết nối` (như cũ)
- 5xx được retry giữ nguyên như 001 (500, 502, 503, 504).

### 4. Thinking
Không gửi tham số thinking; request giữ nguyên `generationConfig` như spec 001.

### 5. Thời gian chờ cho 429
- Nguồn thời gian chờ: lấy giá trị **đọc được** đầu tiên theo thứ tự `retryDelay` trong
  `error.details` → header `Retry-After` → ô 1/2/4 (D9). Nguồn có mặt mà không đọc được thì
  bỏ qua, xét nguồn sau. Vị trí và định dạng chính xác theo kết quả tra P2.
- Giá trị **không đọc được**: HTTP-date, ≤ 0, số âm, `NaN`, `inf`, chuỗi sai định dạng.
- Giá trị đọc được thì làm tròn **lên** giây nguyên (6.2 → 7, 0.3 → 1). Mọi so sánh và mọi
  thông báo dùng số đã làm tròn.
- Lần chờ thứ n dùng ô thứ n của (1, 2, 4). Chỉ 429 lấy được giá trị từ `retryDelay` hoặc
  `Retry-After` mới thay giá trị của ô đó; vẫn tính là một lần thử lại. Ví dụ: 503 → 429 không
  có đề xuất thì lần chờ thứ 2 là 2s; 503 → 429 đề xuất 6.2s thì lần chờ thứ 2 là 7s.
- Đề xuất (sau làm tròn) > 30s: nhóm "429 đề nghị chờ quá lâu", không chờ, dừng ngay ở bất kỳ
  lần thử nào, exit 3. Đúng 30s thì vẫn chờ.
- 408 và 5xx không đổi: vẫn 1/2/4s, kể cả khi có `Retry-After`.

### 6. 402 và FAILED_PRECONDITION
HTTP 402, và lỗi có `error.status = "FAILED_PRECONDITION"` đi kèm **bất kỳ** mã HTTP không retry
được, thuộc nhóm mới "Thanh toán hoặc khu vực": không retry, exit 2. Phân loại theo `status`,
không phụ thuộc mã HTTP; P3 chỉ để điền mã ở Ví dụ E. `FAILED_PRECONDITION` đi kèm mã retry
được (ví dụ 503) thì vẫn retry (mục 7, bước 1). 400 có lý do `API_KEY_INVALID` vẫn là "Key hoặc
model sai" (mục 7, bước 2). 401, 403, 404 không có `FAILED_PRECONDITION` giữ gợi ý như 001.
Các 4xx khác giữ nhóm "Request không hợp lệ", exit 1.

### 7. Thứ tự phân loại mỗi lần thử
Mỗi lần thử thất bại được xếp vào nhóm đầu tiên khớp, theo thứ tự:

1. Mã HTTP retry được (408, 429, 500, 502, 503, 504), bất kể `error.status`:
   1. 429 có đề xuất đọc được > 30s: "429 đề nghị chờ quá lâu". Kiểm **trước** bước hết lượt.
   2. Đã đủ 4 lần thử: "Lỗi tạm thời".
   3. Còn lại: chờ (mục 5) rồi thử lại.
2. 400 có lý do `API_KEY_INVALID`: "Key hoặc model sai", gợi ý như 001.
3. Thanh toán hoặc khu vực: 402; hoặc `error.status = "FAILED_PRECONDITION"` với bất kỳ mã
   HTTP nào.
4. 401, 403, 404: "Key hoặc model sai", gợi ý như 001.
5. 5xx còn lại: "Lỗi dịch vụ khác" (exit 3).
6. Các mã còn lại: "Request không hợp lệ" (exit 1).

Lỗi transport: `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`,
`ProxyError` đi như mã retry được (bước 1.2, 1.3); các lỗi transport khác đi theo mục 3.

### Nhóm lỗi thêm và đổi so với bảng lỗi của 001
`<n>` là số lần thử đã thực hiện, tính cả lần đang lỗi. `<message>` cắt và che key như 001.

| Nhóm | Gồm | Retry? | Người dùng thấy (stderr) | exit |
|---|---|---|---|---|
| Lỗi tạm thời (**đổi**) | HTTP 408, 429 (đề xuất ≤ 30s hoặc không có), 500, 502, 503, 504; `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`, `ProxyError` | Có, tối đa 3 lần thử lại | `Lỗi: Gemini không phản hồi sau 4 lần thử (<lỗi cuối>)`. Lỗi cuối là 429 thì thêm ` Nếu lỗi kéo dài, kiểm tra hạn mức và thanh toán của tài khoản Gemini.` | 3 |
| Ngoài dự kiến (**đổi**) | thêm `UnsupportedProtocol`, `LocalProtocolError` (trong 001 thuộc "Lỗi tạm thời") | Không | như 001: `Lỗi không mong đợi: <tên loại exception>: <chi tiết>` | 1 |
| Hết thời gian chờ trả lời (**mới**) | `ReadTimeout` ở bất kỳ lần thử nào | Không | `Lỗi: Gemini không gửi gì trong 60s (đã thử <n> lần). Không thử lại để tránh chờ lâu và bị tính phí lại.` | 3 |
| Mất kết nối khi đang chờ trả lời (**mới**) | `ReadError`, `RemoteProtocolError`, `CloseError` và mọi `httpx.TransportError` khác không có tên ở mục 3 | Không | `Lỗi: mất kết nối với Gemini khi đang chờ trả lời (sau <n> lần thử). Không thử lại để tránh bị tính phí nhiều lần.` | 3 |
| 429 đề nghị chờ quá lâu (**mới**) | 429 có đề xuất đọc được > 30s ở bất kỳ lần thử nào | Không | `Lỗi từ Gemini (HTTP 429): <message> Gemini đề nghị chờ <số giây đã làm tròn>s; hãy thử lại sau. Nếu lỗi kéo dài, kiểm tra hạn mức và thanh toán của tài khoản Gemini.` | 3 |
| Thanh toán hoặc khu vực (**mới**) | HTTP 402; `FAILED_PRECONDITION` với bất kỳ mã không retry được, trừ 400 `API_KEY_INVALID` | Không | `Lỗi từ Gemini (HTTP <mã>): <message> Kiểm tra thanh toán (billing) và khu vực của tài khoản Gemini.` | 2 |

### Ví dụ
Ví dụ A, không đặt `GEMINI_MODEL`:

    $ uv run --env-file .env lla ask "Nghỉ việc phải báo trước bao nhiêu ngày?"
    {"answer": "...", ..., "model": "<phiên bản API báo, hoặc gemini-3.6-flash>", ...}
    exit 0

Ví dụ B, timeout read ở lần thử đầu (chỉ 1 request được gửi, không có dòng "Đang thử lại"):

    stderr: Lỗi: Gemini không gửi gì trong 60s (đã thử 1 lần). Không thử lại để tránh
            chờ lâu và bị tính phí lại.
    exit 3

Ví dụ C, 429 có thời gian chờ đề xuất 6.2s, lần 2 thành công:

    stderr: Đang thử lại (1/3) sau 7s: HTTP 429
    stdout: {"answer": ...}
    exit 0

Ví dụ D, 429 với thời gian chờ đề xuất 45s:

    stderr: Lỗi từ Gemini (HTTP 429): <message> Gemini đề nghị chờ 45s; hãy thử lại sau.
            Nếu lỗi kéo dài, kiểm tra hạn mức và thanh toán của tài khoản Gemini.
    exit 3

Ví dụ E, tài khoản chưa bật thanh toán hoặc khu vực không được hỗ trợ:

    stderr: Lỗi từ Gemini (HTTP <mã theo P3>): <message> Kiểm tra thanh toán (billing) và
            khu vực của tài khoản Gemini.
    exit 2

## Tiêu chí chấp nhận
- [ ] Mỗi ví dụ A–E có ít nhất 1 test; test không gọi mạng thật, không ngủ thật (như 001)
- [ ] Model mặc định test qua `cli.main`: `GEMINI_MODEL` không đặt, rỗng, chỉ có khoảng trắng
      thì model truyền xuống là `gemini-3.6-flash` (mỗi ca có test)
- [ ] `make_timeout()` trả `httpx.Timeout` connect 10s, read 60s, write 10s, pool 10s (có test);
      client thật dùng hàm này (PR chỉ ra dòng)
- [ ] `ReadTimeout` ở lần đầu: `send` được gọi đúng 1 lần, không có dòng "Đang thử lại", exit 3
      (có test)
- [ ] 503 → 503 → `ReadTimeout`: `send` gọi 3 lần, đúng 2 dòng log, chờ [1, 2], exit 3,
      thông báo có "đã thử 3 lần" (có test)
- [ ] `ConnectError`, `ConnectTimeout`, `WriteError`, `WriteTimeout`, `PoolTimeout`,
      `ProxyError` luôn lỗi: gọi 4 lần, chờ [1, 2, 4], dòng log đúng mẫu ở mục 3, exit 3, và
      `<lỗi cuối>` trong thông báo cuối đúng mẫu (`lỗi kết nối` hoặc
      `hết thời gian kết nối 10s`) (mỗi loại có test)
- [ ] `ReadError`, `RemoteProtocolError`, `CloseError`: `send` gọi 1 lần, không chờ, exit 3,
      đúng thông báo của nhóm "Mất kết nối khi đang chờ trả lời" với "sau 1 lần thử" (mỗi loại
      có test); 503 → `ReadError`: `send` gọi 2 lần, thông báo có "sau 2 lần thử", exit 3
      (có test)
- [ ] `UnsupportedProtocol` và `LocalProtocolError`: `send` gọi 1 lần, không chờ, exit 1 (mỗi
      loại có test)
- [ ] 429 có thời gian đề xuất ≤ 30s: hàm chờ nhận đúng số giây đã làm tròn lên (có test,
      gồm 6.2 → 7 và 0.3 → 1); đúng 30s thì vẫn chờ; > 30s: gọi 1 lần, không chờ, exit 3,
      thông báo có số giây đã làm tròn (có test, gồm 30.2 → "31s");
      > 30s ở lần thử thứ 4 vẫn ra nhóm "429 đề nghị chờ quá lâu" (có test)
- [ ] Giá trị đề xuất không đọc được, test ở **lần chờ thứ 2**: 503 → 429 có giá trị hỏng thì
      chờ [1, 2]. Cho cả `retryDelay` và `Retry-After`, mỗi giá trị một test: số âm, 0, `NaN`,
      `inf`, `"abc"`, HTTP-date; riêng `retryDelay` thêm `"6.2"` (thiếu `s`)
- [ ] `retryDelay` hỏng + `Retry-After: 5` thì chờ 5s (có test); có cả `retryDelay` lẫn
      `Retry-After`, đều đọc được và khác nhau, thì dùng `retryDelay` (có test); 503 → 429 không
      đề xuất thì chờ [1, 2] (có test)
- [ ] 503 có `Retry-After: 60` luôn lỗi: gọi 4 lần, chờ [1, 2, 4], không dừng sớm (có test);
      408 luôn lỗi: chờ [1, 2, 4] (có test)
- [ ] Hết lượt với lỗi cuối là 429 thì thông báo có gợi ý D10 (có test); lỗi cuối là 503 thì
      không có (có test)
- [ ] 402 thì exit 2 kèm gợi ý D6 (có test); `FAILED_PRECONDITION` + 403 thì exit 2 kèm gợi ý
      D6, không phải gợi ý của 403 (có test); `FAILED_PRECONDITION` + 503 thì được retry (có
      test); 400 không có `status` đặc biệt (không `FAILED_PRECONDITION`, không
      `API_KEY_INVALID`) thì exit 1 (có test); 403 không có `FAILED_PRECONDITION` giữ gợi ý
      của 001
- [ ] Mọi test cũ của 001 vẫn xanh, trừ test phải đổi theo bảng "Thay đổi"; PR liệt kê từng
      test đã đổi và lý do
- [ ] Không gửi tham số thinking: đã được phủ bởi `test_request_body` (so toàn bộ
      `generationConfig`); test này phải giữ nguyên phép so sánh toàn bộ
- [ ] Không có con số nào gõ cứng trong chuỗi thông báo; số lấy từ hằng số (reviewer kiểm diff)
- [ ] PR ghi thời gian chạy xấu nhất 450s ≈ 7,5 phút (D11); chủ repo đã chấp nhận
- [ ] Không thêm dependency
- [ ] `uv run pytest -q` và `uv run ruff check .` đều sạch
- [ ] Chủ repo chạy thật ví dụ 1 không đặt `GEMINI_MODEL`, dán output và thời gian vào PR, đến
      khi đủ **3 lần thành công** (exit 0, không `MAX_TOKENS`). Lần nào gặp 503 hoặc lỗi dịch vụ
      thì ghi nhận vào PR rồi chạy lại; không tính là trượt
- [ ] PR của 001b được thêm **đúng 1 dòng** ở đầu spec 001 (ngay dưới tiêu đề) trỏ sang
      `001b-on-dinh-goi-gemini.md`, liệt kê các mục bị thay: model mặc định; timeout, retry
      timeout và lỗi kết nối; chờ 429; 402/`FAILED_PRECONDITION`; Đề xuất 1, 4 và một phần 3.
      Không sửa gì khác trong spec 001

## Không làm trong spec này
- Tự chuyển sang model dự phòng khi model chính lỗi
- Đổi mức thinking (D4)
- Streaming (giải được chuyện chờ byte đầu, nhưng đổi hợp đồng đầu ra của 001)
- Hạn chót tổng cho mỗi lần thử hoặc cho cả lệnh (phần còn lại của Đề xuất 3 trong 001)
- Jitter (Đề xuất 5 của 001)
- `finishReason = CONTINUATION` (Đề xuất 2 của 001)
- Dùng thời gian chờ server đề xuất cho mã khác 429
- Phân loại 429 theo loại hạn mức (theo phút, theo ngày, hạn mức 0 khi chưa bật thanh toán);
  gợi ý D10 thay thế tạm
- Eval chất lượng câu trả lời khi đổi model

## Câu hỏi mở
Plan của phiên hiện thực phải tra qua Context7, không dựa vào trí nhớ. Kết quả tra P1–P3 ghi
vào mục "Đề xuất" dưới tiêu đề "Kết quả tra cứu", kèm nguồn; chủ repo duyệt cùng Plan trước
khi code.
1. (P1) `gemini-3.6-flash` còn là tên hiện hành không, có lịch ngừng hỗ trợ không. Nếu ngừng
   trong vòng 3 tháng thì dừng lại báo chủ repo trước khi code. Không tìm được thông tin thì
   làm tiếp và ghi rõ vào PR.
2. (P2) Gemini báo thời gian chờ của 429 ở đâu: header `Retry-After`,
   `google.rpc.RetryInfo.retryDelay` trong `error.details`, hay cả hai; định dạng của từng
   nguồn (ví dụ `"6.2s"`). Thứ tự ưu tiên đã chốt ở D9.
3. (P3) Lỗi thanh toán hoặc khu vực của Gemini (`FAILED_PRECONDITION`) thường đi kèm mã HTTP
   nào. Chỉ dùng để điền mã ở Ví dụ E; phân loại không phụ thuộc P3 (D8).
4. Chia PR: mỗi PR < 300 dòng diff, 1 mục đích. Gợi ý: PR1 model + timeout + lỗi transport
   (mục 1–4), PR2 429 + 402/`FAILED_PRECONDITION` + thứ tự phân loại (mục 5–7). Plan chốt cách
   chia.

## Đề xuất
(Claude Code ghi vào đây, không tự làm)

### Kết quả tra cứu (2026-12-02)
Tra qua Context7. Lần thử đầu Context7 lỗi kết nối TLS nên đã đọc thêm trực tiếp
aistudio.google.com/docs (ai.google.dev chuyển hướng sang đó); hai đường cho kết quả khớp nhau.

1. **P1**: `gemini-3.6-flash` là model **Stable**, GA ngày 21/07/2026, bảng deprecations ghi
   "No shutdown date announced". Không ngừng trong 3 tháng tới, nên làm tiếp. `gemini-3.8-flash`
   cũng Stable, chưa có ngày ngừng.
   Nguồn: Context7 `/websites/ai_google_dev_gemini-api`:
   ai.google.dev/gemini-api/docs/deprecations, ai.google.dev/gemini-api/docs/models/gemini-3.6-flash,
   ai.google.dev/gemini-api/docs/changelog (mục 21/07/2026).
2. **P2**: Tài liệu Gemini **không nói** 429 báo thời gian chờ ở đâu: không nhắc `Retry-After`,
   `RetryInfo` hay `retryDelay`, chỉ khuyên exponential backoff. AIP-193 chỉ định nghĩa
   `error.details` là danh sách phần tử có `@type`. Log Buổi 3 không lưu body của 429.
   Hiện thực theo D9 và các ca test của spec: `retryDelay` đọc ở phần tử `details` có
   `@type` = `type.googleapis.com/google.rpc.RetryInfo`, dạng chuỗi `"<số>s"`; `Retry-After`
   đọc là số giây. **Chưa xác nhận bằng 429 thật**: lần sau gặp 429, chủ repo dán body và
   header vào PR để đối chiếu.
   Nguồn: Context7 `/websites/ai_google_dev_gemini-api`: ai.google.dev/gemini-api/docs/troubleshooting
   (mục Retry strategy), ai.google.dev/gemini-api/docs/generate-content/api-errors,
   ai.google.dev/gemini-api/docs/rate-limits; Context7 `/aip-dev/google.aip.dev`: AIP-193.
3. **P3**: Bảng lỗi chính thức ghi `400 FAILED_PRECONDITION`: "Gemini API free tier is not
   available in your country. Please enable billing on your project in Google AI Studio."
   Ví dụ E dùng **HTTP 400**. Thêm: 402 có thật ("Your Prepay credit balance is depleted") và
   đi kèm `status` = `RESOURCE_EXHAUSTED`, không phải `FAILED_PRECONDITION`; vì vậy 402 phải
   nhận theo mã HTTP, đúng như bước 3 mục 7.
   Nguồn: Context7 `/websites/ai_google_dev_gemini-api`:
   ai.google.dev/gemini-api/docs/generate-content/api-errors (bảng HTTP error codes),
   ai.google.dev/gemini-api/docs/api-errors, ai.google.dev/gemini-api/docs/billing (mục Prepay).
