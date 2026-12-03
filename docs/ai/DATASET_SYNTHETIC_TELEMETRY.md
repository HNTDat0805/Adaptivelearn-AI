# AdaptiveLearn AI — Dataset Specification & Synthetic Telemetry Testing

> **Document Type**: Dataset Audit, Signal Mapping Specification & Scenario Ground-Truth Contract  
> **Status**: Active Testing Specification (Phase 09 — AI Attention Monitoring)  
> **Source Directory**: `docs/Students Attention Detection Dataset/`  
> **Generator Implementation**: `backend/tests/synthetic_telemetry.py`  
> **Regression Suite**: `backend/tests/test_dataset_synthetic_telemetry.py`

---

## 1. Dataset Inventory (Observed Files)

All CSV files in `docs/Students Attention Detection Dataset/` were inspected directly:

| File | Format | Size (Bytes) | Data Rows | Header Columns | Schema Variant | Compatibility |
|---|---|---:|---:|---:|---|---|
| `attention_detection_dataset_v1.csv` | UTF-8 CSV | `440,743` | `4,000` | `17` | `v1_v2_17col` | Compatible (Face + Pose subset) |
| `attention_detection_dataset_v2.csv` | UTF-8 CSV | `650,206` | `6,000` | `17` | `v1_v2_17col` | Compatible (Face + Pose subset) |
| `attention_detection_dataset_v3.csv` | UTF-8 CSV | `1,609,237` | `6,244` | `38` | `v3_38col` | Compatible with distinct adapter (`face_conf`, `head_pose`, `'None'` guards) |

- **Total rows across all 3 files**: `16,244` data rows (`4,000 + 6,000 + 6,244`).
- **Missing across all 3 files**: None of the files contain `timestamp`, `captured_at`, `session_id`, camera hardware lifecycle states (`CAMERA_DISABLED`, `CAMERA_UNAVAILABLE`, `CAMERA_STREAM_INTERRUPTED`), or browser focus events (`TAB_SWITCH`, `WINDOW_BLUR`, `WINDOW_FOCUS`).

---

## 2. Field-Level Schema & Capability Matrix

### 2.1. Schema Variant A — `v1_v2_17col` (`attention_detection_dataset_v1.csv`, `attention_detection_dataset_v2.csv`)

| Trường | Kiểu dữ liệu | Giá trị hợp lệ | Có thể sử dụng | Giới hạn |
|---|---|---|---|---|
| `no_of_face` | `int` | `>= 0` (quan sát: `0`, `1`, `2`) | Có — Observation Signal | Không phân biệt được "rời khung hình" với "tắt camera" nếu thiếu camera state |
| `face_x` | `float` | Pixel `x` (`-19.27` .. `521.51`) | Chỉ lưu làm metadata tham khảo | Hệ thống không lưu/truyền tọa độ bounding box thô |
| `face_y` | `float` | Pixel `y` (`-40.65` .. `434.43`) | Chỉ lưu làm metadata tham khảo | Có giá trị âm khi bbox chạm biên ảnh; không dùng suy luận hành vi |
| `face_w` | `float` | `>= 0.0` (`0.0` .. `486.33`) | Chỉ lưu làm metadata tham khảo | Bằng `0` khi `no_of_face = 0`; không dùng trong detector backend |
| `face_h` | `float` | `>= 0.0` (`0.0` .. `486.35`) | Chỉ lưu làm metadata tham khảo | Bằng `0` khi `no_of_face = 0`; không dùng trong detector backend |
| `face_con` | `float` | `0.0` .. `100.0` (quan sát: `0.0` hoặc `50.06` .. `98.51`) | Có — chuẩn hóa `raw / 100.0` thành `confidence` (`0.0` .. `1.0`) | Khi `no_of_face = 0`, cột này luôn bằng `0.0` (điểm bbox, không phải độ tin cậy cảm biến) |
| `no_of_hand` | `int` | `0`, `1`, `2`, `3` | Không được hệ thống hỗ trợ | Frontend chỉ chạy `FaceLandmarker`, không có `HandLandmarker` |
| `pose` | `str` | `forward`, `down`, `left`, `right` (`up` hợp lệ nếu xuất hiện) | Có — Observation Signal | Khi `no_of_face = 0`, file vẫn giữ giá trị `pose` cũ (phải bỏ qua khi `no_of_face != 1`) |
| `pose_x` | `float` | Góc thực hữu hạn (`-19.99` .. `40.55`) | Chỉ lưu làm metadata (`pose_x`) | Một số dòng `pose = down` cố định `-15`, không khớp tuyệt đối ngưỡng Euler `22°`/`20°` của MediaPipe |
| `pose_y` | `float` | Góc thực hữu hạn (`-38.63` .. `36.57`) | Chỉ lưu làm metadata (`pose_y`) | Không đủ để suy ra ánh mắt (`GAZE_AWAY`) nếu thiếu dữ liệu mắt |
| `phone` | `int` | `0`, `1` | Không được hệ thống hỗ trợ | Hệ thống không có object detector nhận diện điện thoại |
| `phone_x` | `float` | `0.0` .. `546.0` | Không được hệ thống hỗ trợ | Bounding box điện thoại không được hỗ trợ |
| `phone_y` | `float` | `0.0` .. `447.0` | Không được hệ thống hỗ trợ | Bounding box điện thoại không được hỗ trợ |
| `phone_w` | `float` | `0.0` .. `640.0` | Không được hệ thống hỗ trợ | Bounding box điện thoại không được hỗ trợ |
| `phone_h` | `float` | `0.0` .. `480.0` | Không được hệ thống hỗ trợ | Bounding box điện thoại không được hỗ trợ |
| `phone_con` | `float` | `0.0` .. `0.9316` | Không được hệ thống hỗ trợ | Độ tin cậy nhận diện điện thoại không thuộc phạm vi hệ thống |
| `label` | `int` | `0`, `1` | **Cấm dùng làm ground truth** | Nhãn nhị phân phụ thuộc `phone` và quy tắc ngoài hệ thống (`604` dòng ở `v1` và `791` dòng ở `v2` có `no_of_face=1, pose=forward` nhưng `label=1`) |

### 2.2. Schema Variant B — `v3_38col` (`attention_detection_dataset_v3.csv`)

| Trường | Kiểu dữ liệu | Giá trị hợp lệ | Có thể sử dụng | Giới hạn |
|---|---|---|---|---|
| `face_present` | `int` (`0`/`1`) | `0`, `1` (phải khớp dấu với `no_of_face > 0`) | Có — kiểm tra tính nhất quán với `no_of_face` | Nếu `face_present = 0` nhưng `no_of_face > 0` (hoặc ngược lại) thì loại bỏ dòng |
| `no_of_face` | `int` | `>= 0` (`0`: 35, `1`: 6201, `2`: 8) | Có — Observation Signal | Chỉ có `8` dòng `>= 2` khuôn mặt trong `v3` |
| `face_conf` | `float` | `0.0` .. `100.0` (`0.0` hoặc `50.06` .. `99.23`) | Có — chuẩn hóa `face_conf / 100.0` | Tương tự `face_con`, bằng `0.0` khi `no_of_face = 0` |
| `head_pose` | `str` | `forward`, `left`, `right`, `down`, hoặc `'None'` (`259` dòng) | Có một phần | Khi `head_pose == 'None'`, **không đủ dữ liệu hướng đầu** (chỉ phát `FACE_PRESENT`, không tự suy diễn hướng đầu) |
| `head_pitch`, `head_yaw`, `head_roll` | `float` | `-0.0767` .. `0.0740` | Chỉ lưu làm metadata | Đơn vị tỷ lệ/radian nhỏ, không phải độ Euler chuẩn của `FaceLandmarker` |
| `face_x/y/w/h`, `left_eye_*`, `right_eye_*`, `nose_tip_*`, `mouth_*` | `float` | Tọa độ pixel ảnh | Không đủ thông tin / chỉ tham khảo | Chỉ có 5 điểm mặt rời rạc trên ảnh gốc, không phải 478 normalized landmarks của MediaPipe |
| `gaze_on_screen`, `gaze_direction`, `gazePoint_x/y`, `pupil_*` | `int`/`str`/`float` | `center`, `top_left`, `top_right`, `bottom_left`, `bottom_right`, `'None'` (`1,179` dòng) | Không đủ độ tin cậy để làm ground truth | Sinh từ pipeline ngoài và có `1,179` dòng `'None'`; không tương đương blendshape/iris 478 điểm của client |
| `hand_count`, `left_hand_*`, `right_hand_*`, `hand_obj_interaction` | `int`/`float` | `0`..`3`, tọa độ tay | Không được hệ thống hỗ trợ | Hệ thống không theo dõi bàn tay hay tương tác vật thể |
| `phone_present`, `phone_loc_x/y`, `phone_conf` | `int`/`float` | `0`/`1`, tọa độ, `0.0`..`0.9337` | Không được hệ thống hỗ trợ | Hệ thống không nhận diện điện thoại |
| `label` | `int` | `0`, `1` | **Cấm dùng làm ground truth** | `1,920` dòng ở `v3` có `no_of_face=1, head_pose=forward` nhưng vẫn gắn `label=1` (`1,577` dòng không có điện thoại) |

---

## 3. Five-Tier Field Classification

1. **Các trường có thể chuyển thành `ObservationSignal`**:
   - `no_of_face` (+ kiểm tra chéo `face_present` ở `v3`)
   - `face_con` / `face_conf` (sau khi chuẩn hóa `raw / 100.0` sang `[0.0, 1.0]`)
   - `pose` / `head_pose` (chỉ khi `no_of_face == 1` và giá trị thuộc `forward | down | left | right | up`)
2. **Các trường chỉ được lưu làm metadata tham khảo (`signal_metadata`)**:
   - `pose_x`, `pose_y` (`v1`, `v2`) và `head_pitch`, `head_yaw`, `head_roll` (`v3`)
   - Thông tin truy vết nguồn (`dataset_file`, `dataset_row`, `schema_variant`, `raw_face_confidence_pct`)
3. **Các trường KHÔNG được hệ thống hỗ trợ (cấm sinh signal giả)**:
   - Điện thoại: `phone`, `phone_x`, `phone_y`, `phone_w`, `phone_h`, `phone_con`, `phone_present`, `phone_loc_x`, `phone_loc_y`, `phone_conf`
   - Bàn tay & vật thể: `no_of_hand`, `hand_count`, `left_hand_x`, `left_hand_y`, `right_hand_x`, `right_hand_y`, `hand_obj_interaction`
   - Tọa độ hộp giới hạn thô: `face_x`, `face_y`, `face_w`, `face_h`
4. **Các trường KHÔNG đủ thông tin để suy luận trạng thái trong kiến trúc hiện tại**:
   - `head_pose == 'None'` (`259` dòng trong `v3`): không suy diễn hướng đầu.
   - `gaze_direction == 'None'` (`1,179` dòng trong `v3`), tọa độ mắt/mũi/miệng 2D rời rạc, và hoàn toàn không có trường nhắm mắt (`eyeBlink`) hay trạng thái camera/trình duyệt.
5. **Các trường CẤM dùng làm ground truth**:
   - `label`: Nhãn nhị phân `0/1` mâu thuẫn trực tiếp với phạm vi cảm biến của hệ thống và vi phạm nguyên tắc đạo đức $\text{Observed Signal} \neq \text{Cheating Verdict}$. Tuyệt đối không tính Accuracy, Precision, Recall hay F1 theo cột `label`.

---

## 4. Mapping Dataset to AdaptiveLearn AI Contracts

| Điều kiện Dataset | `SignalType` thực tế (`models/monitoring.py`) | Detector xử lý (`detectors.py`) | Quy tắc chuẩn hóa & Metadata |
|---|---|---|---|
| `no_of_face == 0` | `FACE_ABSENT` (tương thích `NO_FACE_DETECTED`) | `FacePresenceDetector` + `AnomalyAggregator` | `signal_value="no_face_in_frame"`, `confidence=0.9` (giữ `raw_face_confidence_pct=0.0` trong `signal_metadata`) |
| `no_of_face == 1` | `FACE_PRESENT` | `FacePresenceDetector` | `confidence = raw_conf / 100.0`; nếu `< MONITORING_CONFIDENCE_THRESHOLD` (`0.5`), detector tự chuyển thành `FACE_DETECTION_UNCERTAIN` |
| `no_of_face >= 2` | `MULTIPLE_FACES_DETECTED` | `FacePresenceDetector` + `AnomalyAggregator` | `signal_value=f"face_count_{no_of_face}"`, tổng hợp `ANOMALY_MULTIPLE_PERSONS` (`MULTIPLE_PERSON_SIGNAL`) |
| `pose == "forward"` (với `no_of_face == 1`) | `HEAD_FORWARD` (+ `HEAD_DIRECTION_CHANGED` khi chuyển trạng thái) | `GazeAttentionDetector` | Phá chuỗi lệch hướng đầu/nhìn lệch màn hình trong `AnomalyAggregator` |
| `pose == "down"` (với `no_of_face == 1`) | `HEAD_DOWN` (+ `HEAD_DIRECTION_CHANGED`) | `GazeAttentionDetector` + `AnomalyAggregator` | Lưu `pose_x`, `pose_y`, `head_direction="down"` trong `signal_metadata`; chuỗi `>= 15.0s` sinh `ANOMALY_REPEATED_STATE` (`POSSIBLE_ATTENTION_DROP`) |
| `pose in {"left", "right", "up"}` (với `no_of_face == 1`) | `HEAD_AWAY` (+ `HEAD_DIRECTION_CHANGED`) | `GazeAttentionDetector` + `AnomalyAggregator` | Lưu `pose_x`, `pose_y`, `head_direction=pose`; chuỗi `>= 15.0s` sinh `ANOMALY_REPEATED_STATE` (`POSSIBLE_ATTENTION_DROP`) |

---

## 5. Timestamped Scenario Ground Truth Suite (SCENARIO 01 – SCENARIO 10)

Khoảng cách thời gian giữa các frame được tính động từ `Settings.MONITORING_MEDIAPIPE_FPS` ($\Delta t = 1 / \text{FPS}$, mặc định $1 / 2.0 = 0.5\text{s}$) với `seed` cố định để tái lập 100% kết quả:

1. **SCENARIO 01 — NORMAL**: Dòng `no_of_face=1, pose=forward, confidence >= 0.5` liên tục → phát `FACE_PRESENT`, `HEAD_FORWARD`, `0` anomaly, `NORMAL_OBSERVATION`, `0` `TeacherAlert`.
2. **SCENARIO 02 — FACE ABSENCE**: Kiểm chứng 1 frame đơn lẻ không tạo cảnh báo; chuỗi `no_of_face=0` kéo dài `>= MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS` (`10.0s`) phát `ANOMALY_SUSTAINED_ABSENCE` (`PROLONGED_ABSENCE_SIGNAL`) và cảnh báo `absence`.
3. **SCENARIO 03 — MULTIPLE FACES**: `no_of_face=1` bình thường chuyển sang `no_of_face >= 2` → phát `MULTIPLE_FACES_DETECTED` + `ANOMALY_MULTIPLE_PERSONS`, không nhầm với `FACE_ABSENT`.
4. **SCENARIO 04 — HEAD AWAY**: `forward` chuyển sang `left`/`right` kéo dài `>= MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS` (`15.0s`) → phát `HEAD_DIRECTION_CHANGED`, `HEAD_AWAY`, `ANOMALY_REPEATED_STATE` (`POSSIBLE_ATTENTION_DROP`).
5. **SCENARIO 05 — HEAD DOWN**: `forward` chuyển sang `down` liên tục kèm `pose_x`/`pose_y` hợp lệ → phát `HEAD_DOWN`, giữ nguyên metadata góc đầu và ngôn từ trung lập (không kết luận gian lận).
6. **SCENARIO 06 — RECOVERY**: Chuỗi `FACE_ABSENT` vượt ngưỡng sau đó `FACE_PRESENT` quay lại → đóng phân đoạn `NO_FACE_DETECTED`, mở phân đoạn `FACE_PRESENT` trong `MonitoringAggregate` và ghi nhận `recovered=True` trên cảnh báo.
7. **SCENARIO 07 — CAMERA DISABLED**: Fixture sinh `CAMERA_DISABLED` → cập nhật `camera_state="camera_disabled"`, tạo đúng cảnh báo `camera_off` (`tắt cam`), giữ phiên `ACTIVE`, tuyệt đối không tạo `FACE_ABSENT`, `TAB_SWITCH`, `WINDOW_BLUR` hay `POSSIBLE_ATTENTION_DROP`.
8. **SCENARIO 08 — TAB SWITCH**: Fixture sinh `TAB_SWITCH` + `WINDOW_BLUR` → tạo cảnh báo `tab_switch` (`làm việc riêng`), giữ nguyên `camera_state="camera_stream_started"`, không gộp thành `camera_off`.
9. **SCENARIO 09 — MIXED SIGNALS**: Kết hợp camera đang bật + `FACE_PRESENT` + `HEAD_AWAY` kéo dài + `MULTIPLE_FACES_DETECTED` + `TAB_SWITCH` → các cảnh báo `distracted`, `multi_face` và `tab_switch` cùng tồn tại độc lập trong `teacher_alerts`, không ghi đè nhau.
10. **SCENARIO 10 — INVALID DATA**: Kiểm thử `confidence` `null`/âm/`>100`/`NaN`, `pose` sai, `no_of_face` âm, `timestamp` vượt `MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS`, và thiếu `signal_type` → bị từ chối an toàn, không crash và không sinh cảnh báo giả.

---

## 6. Báo cáo Định lượng Thực thi (`seed = 20261202`)

Kết quả định lượng thực tế từ `SyntheticTelemetryGenerator.run_all_scenarios()` (không sử dụng cột `label` làm ground truth):

- **Tổng số dòng đọc (`rows_read`)**: `16,250` (`16,244` dòng từ 3 file CSV thực tế + `6` dòng CSV lỗi chủ đích trong `SCENARIO_10_INVALID_DATA`)
- **Số dòng hợp lệ (`valid_rows_count`)**: `16,244` (`4,000` từ `v1` + `6,000` từ `v2` + `6,244` từ `v3`)
- **Số dòng CSV bị loại (`rejected_rows_count`)**: `6` (`scenario10_confidence_null: 1`, `scenario10_confidence_negative: 1`, `scenario10_confidence_above_100: 1`, `scenario10_confidence_nan_or_infinity: 1`, `scenario10_invalid_pose: 1`, `scenario10_negative_face_count: 1`; kèm 2 payload sai drift thời gian & thiếu `signal_type` bị từ chối tại tầng schema/service)
- **Tổng số `ObservationSignal` đã sinh (`total_signals_generated`)**: `228`
- **Số kịch bản đạt / thất bại (`scenarios_passed` / `scenarios_failed`)**: **`10 / 0`**

| Kịch bản | Đạt | Signals sinh | Signals lưu (kèm anomaly tổng hợp) | Anomaly tổng hợp | Canonical Event | `ObservationStatus` | `camera_state` | Danh mục `TeacherAlert` active |
|---|---:|---:|---:|---|---|---|---|---|
| `SCENARIO_01_NORMAL` | `PASS` | `7` | `7` | `[]` | `NORMAL_OBSERVATION` | `NORMAL_OBSERVATION` | `camera_stream_started` | `[]` |
| `SCENARIO_02_FACE_ABSENCE` | `PASS` | `23` | `23` | `ANOMALY_SUSTAINED_ABSENCE` | `PROLONGED_ABSENCE_SIGNAL` | `OBSERVATION_REQUIRES_ATTENTION` | `camera_stream_started` | `["absence"]` |
| `SCENARIO_03_MULTIPLE_FACES` | `PASS` | `6` | `7` | `ANOMALY_MULTIPLE_PERSONS` | `MULTIPLE_PERSON_SIGNAL` | `OBSERVATION_REQUIRES_ATTENTION` | `camera_stream_started` | `["multi_face"]` |
| `SCENARIO_04_HEAD_AWAY` | `PASS` | `57` | `58` | `ANOMALY_REPEATED_STATE` | `POSSIBLE_ATTENTION_DROP` | `OBSERVATION_REQUIRES_ATTENTION` | `camera_stream_started` | `["distracted"]` |
| `SCENARIO_05_HEAD_DOWN` | `PASS` | `43` | `44` | `ANOMALY_REPEATED_STATE` | `POSSIBLE_ATTENTION_DROP` | `OBSERVATION_REQUIRES_ATTENTION` | `camera_stream_started` | `["distracted"]` |
| `SCENARIO_06_RECOVERY` | `PASS` | `25` | `26` | `ANOMALY_SUSTAINED_ABSENCE` | `[]` | `NORMAL_OBSERVATION` | `camera_stream_started` | `["absence"]` (`recovered=true`) |
| `SCENARIO_07_CAMERA_DISABLED` | `PASS` | `1` | `1` | `[]` | `CAMERA_QUALITY_WARNING` | `MONITORING_UNAVAILABLE` | `camera_disabled` | `["camera_off"]` |
| `SCENARIO_08_TAB_SWITCH` | `PASS` | `2` | `2` | `[]` | `INSUFFICIENT_EVIDENCE` | `INSUFFICIENT_OBSERVATION_DATA` | `camera_stream_started` | `["tab_switch"]` |
| `SCENARIO_09_MIXED_SIGNALS` | `PASS` | `64` | `66` | `ANOMALY_MULTIPLE_PERSONS`, `ANOMALY_REPEATED_STATE` | `MULTIPLE_PERSON_SIGNAL`, `POSSIBLE_ATTENTION_DROP` | `OBSERVATION_REQUIRES_ATTENTION` | `camera_stream_started` | `["distracted", "multi_face", "tab_switch"]` |
| `SCENARIO_10_INVALID_DATA` | `PASS` | `0` | `0` | `[]` | `[]` | `null` | `camera_stream_started` | `[]` |


