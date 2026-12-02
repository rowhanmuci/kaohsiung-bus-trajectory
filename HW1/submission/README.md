# 時空資料庫 HW1：高雄市公車 GPS 資料集

{STUDENT_ID} {NAME}

報告：[{STUDENT_ID}_HW1_report.pdf]({STUDENT_ID}_HW1_report.pdf)（投影片格式，含資料概述、資料品質問題、修復方法、評估與結果）

## 資料夾結構

```
{STUDENT_ID}_HW1/
├── {STUDENT_ID}_HW1_report.pdf   報告
├── README.md
├── requirements.txt            Python 套件版本
├── scripts/                    程式（執行順序見下方）
├── data/
│   ├── raw/bus_gps_kaohsiung/  原始資料：TDX API 每次輪詢的原始回應，每天一個資料夾；logs/ 是收集紀錄
│   ├── processed/gps/          整理、清理、修復後的資料
│   └── static/                 TDX 公車路線線形、OSM 道路網
└── report/                     程式產生的數據摘要（CSV、JSON）；圖表都在報告 PDF 裡，執行程式會重新畫到 report/figures/
```

## 資料檔

| 檔案 | 內容 | 筆數 |
|---|---|---|
| `data/raw/bus_gps_kaohsiung/<YYYYMMDD>/<HHMMSS>.json.gz` | **原始資料**：每 60 秒一次輪詢的完整 API 回應，沒有任何修改（gzip 壓縮的 JSON） | 2,549 次輪詢 |
| `data/processed/gps/gps_reports_raw.parquet` | 原始資料攤平成表格，**沒有清理**（每次輪詢的每筆回報一列） | 1,138,165 |
| `data/processed/gps/gps_polls.csv` | 每次輪詢的時間與回報數 | 2,549 |
| `data/processed/gps/gps_clean.parquet` | **清理後**的定位點，已切好趟次（`trip_id`）；`x`、`y` 是 TWD97 公尺座標 | 890,024 |
| `data/processed/gps/gps_trips.csv` | 每一趟的摘要：路線、方向、起訖時間、點數、最大間隔 | 18,767 |
| `data/processed/gps/gps_repaired.parquet` | **修復後**的軌跡。`kind`：matched（對到道路）、imputed（斷訊補的點）、offnet／unmatched（路網外，保留原位）；`raw_lon`、`raw_lat` 是修復前的位置，`snap_m` 是移動距離 | 893,167 |
| `report/repair_eval_errors.parquet` | 遮點實驗中每個被遮點的誤差（4 種方法，k = 2、4、8） | 101,384 |
| `data/static/tdx_bus_shape_kaohsiung.json` | TDX 公車路線線形（`/v2/Bus/Shape/City/Kaohsiung`，2026-10-01 版），只用來驗證修復結果 | — |
| `data/static/osm/` | OSM 道路網：`kaohsiung_drive.*`（地圖匹配用）、`kaohsiung_bus_edges.parquet`（另含總站、轉運站內的道路，EDA 和標記用）、`study_area.geojson`（研究範圍） | — |

時間欄位都是台灣時間（UTC+8），沒有時區標記。

## 環境

- Python 3.10：`pip install -r requirements.txt`
- 圖表的中文字型是 Windows 的微軟正黑體（`C:/Windows/Fonts/msjh.ttc`）。在其他系統執行時，請修改 `gps_eda.py`、`repair_figures.py` 開頭的字型路徑。
- 只有收集程式需要 TDX 金鑰：設定環境變數 `TDX_CLIENT_ID`、`TDX_CLIENT_SECRET`，或寫在本資料夾上一層的 `.env`。

## 執行順序

在 `scripts/` 資料夾內執行。附上的資料已經包含每一步的結果，可以從任何一步開始重跑。

| 步驟 | 指令 | 產出 |
|---|---|---|
| Part 1 收集 | `python crawl_tdx_live.py --dataset bus_gps --from 06:00 --until 21:00` | `data/raw/bus_gps_kaohsiung/`（即時資料，過去的日期無法重新收集） |
| 整理 | `python gps_flatten.py` | `gps_reports_raw.parquet`、`gps_polls.csv` |
| 路網 | `python build_osm_network.py --network drive`<br>`python build_osm_network.py --network bus` | `data/static/osm/`（已附上；重新下載會拿到最新的 OSM，可能和附上的版本略有不同） |
| Part 2 EDA | `python gps_eda.py` | `report/eda_summary.csv`、`report/figures/eda_*.png` |
| Part 3 清理 | `python gps_clean.py` | `gps_clean.parquet`、`gps_trips.csv`、`report/clean_summary.csv` |
| Part 3 遮點實驗、調參 | `python repair_eval.py` | `report/repair_params.json`、`repair_eval_summary.csv`、`repair_eval_errors.parquet` |
| Part 3 全量修復 | `python gps_repair.py` | `gps_repaired.parquet`、`report/repair_summary.csv` |
| Part 3 官方路線驗證 | `python route_shape_check.py` | `report/route_shape_check.csv` |
| 圖表 | `python repair_figures.py` | `report/figures/` 其餘的圖 |

共用模組：`tdx.py`（TDX API 客戶端）、`keepawake.py`（收集期間防止 Windows 進入睡眠）、`map_matching.py`（HMM 地圖匹配與沿路網內插）。`repair_eval.py`、`gps_repair.py`、`route_shape_check.py` 會用多核心平行運算。

## 資料來源與授權

- 公車即時 GPS、公車路線線形：資料介接「交通部 TDX 平臺」（https://tdx.transportdata.tw）。
- 道路網：© OpenStreetMap contributors，ODbL 授權。
