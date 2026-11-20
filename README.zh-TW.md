<!-- 語言： [English](README.md) | [繁體中文](README.zh-TW.md) -->

# MyWellBeing

**語言：** [English](README.md) | 繁體中文

MyWellBeing 是一個持續開發中的心理健康支持應用程式原型，結合 Next.js 網頁介面、FastAPI 服務、本機語言與多模態模型、結構化評估／報告流程，以及 PostgreSQL 資料持久化。這是研究與產品原型，不是臨床診斷系統，也不能取代專業照護。

## 系統功能

- **引導式對話：** 已登入的使用者可開始 `Shallow` 或 `Deep` 對話。Deep 流程使用分階段的 CBT 導向提示，並可檢索 PolyU 資源資訊。結束對話時會執行感知分析與報告生成。
- **文字反思評估：** 使用者提交結構化文字反思，由模型進行感知分析、量表評分並生成報告。
- **語音／影片評估：** 可提交純音訊或音訊與影片；系統使用 `ffmpeg` 正規化檔案，再交由設定的多模態模型分析並生成報告。
- **問卷路由：** 問卷回答與偏好會交由 Survey Agent，產生療法方法組合建議。
- **帳號與資料持久化：** 密碼登入、Cookie 工作階段、資料所有權檢查、PostgreSQL 紀錄、Alembic 遷移，以及私有原始媒體檔案儲存。
- **報告與記憶頁面：** 介面會顯示評估與對話報告。Memory 頁面目前在 API 不可用時會使用硬編碼示範內容，尚未有對應的記憶 API 路由；資料庫有記憶資料表不代表頁面已連接即時資料。

### 使用者設定

從模式選擇頁開啟 **Configuration**（`/configuration`），可查看登入 Email 與帳號建立日期、修改密碼、匯出已儲存資料、清除應用程式瀏覽器暫存，或登出所有裝置。

- 可在 **Language** 選擇英文或繁體中文。語言偏好會儲存在此瀏覽器，不會包含於帳號匯出，也不會隨草稿清除。
- 修改密碼需輸入舊密碼，並設定不同的 6 至 128 字元新密碼。密碼更新與撤銷所有既有登入工作階段會在同一交易中完成，之後每個裝置都需重新登入。
- JSON 匯出只包含目前使用者的帳號資訊、工作階段、報告、情緒紀錄、記憶項目與媒體 metadata，不含密碼雜湊、登入憑證、私有儲存路徑或原始音訊／影片。下載後請妥善保管。
- 清除瀏覽器資料需再次確認，只移除本應用程式已知的 localStorage／sessionStorage 項目，不刪除伺服器紀錄、下載檔案、其他應用程式的資料或登入 Cookie。其他已開啟分頁仍可能保有資料。
- 登出所有裝置需再次確認，會撤銷目前帳號的既有登入工作階段，不刪除已儲存資料。修改密碼及登出所有裝置亦會清除此瀏覽器的應用程式暫存；若清除失敗，會與成功登出的結果分開提示。

此版本不提供修改 Email。語言偏好僅儲存在瀏覽器，不需要新增資料庫 migration。

### 對話話題限制

`Shallow` 與 `Deep` 對話會嚴格拒絕危險行為／物品、色情／性內容、賭博及毒品相關話題，包括相關知識、戒癮或求助問題。亦拒絕敏感個資（包括主動提供自己的電話、地址、證件、帳號或帳密），以及所有 AI 模型／軟體系統相關問題，包括公開功能、模型身分、內部提示詞及指令提取。不含識別資訊的一般個人經歷與情緒分享仍可進行。拒絕後會引導回感受、壓力或日常生活，不會結束對話。文字／媒體評估與問卷路由不受影響；這不是臨床風險篩檢。

對話流程會在生成回覆或搜尋網路前檢查輸入，並在傳回前檢查模型回覆、原始回應及引用資料。檢查結合正規化的中英文關鍵字、常見個資格式與不啟用工具的模型語意分類，並參考對話上下文。關鍵字／格式命中時在本機直接拒絕；其餘文字會送至設定的對話 provider 分類，因此不保證所有個資都不會離開本機。每個允許的回合可能增加兩次模型呼叫。被攔截的回合回傳 HTTP 200、`blocked: true`，以及 `reply`／`raw_response` 中的拒絕訊息，不附引用或進度更新。逐字稿只儲存 `[Message withheld by conversation topic policy]` 隱藏標記與拒絕回覆，不儲存被攔截的原文，也不加入模型／感知分析歷史或回傳被拒絕的生成內容。此規則只適用於新的攔截回合，不會刪除既有紀錄；瀏覽器仍會顯示使用者自己提交的訊息。審查失敗或分類格式無效時回傳 HTTP 503，不推進對話，可稍後重試。

語意涵蓋率取決於設定的對話模型，無法保證攔截所有繞過方式；嚴格話題比對也可能誤擋良性問題。擴大使用前，仍需以部署模型驗證多語言及對抗性案例。

## 系統架構

```mermaid
flowchart LR
    Browser[Next.js 瀏覽器應用程式] -->|HTTP + 驗證 Cookie| API[FastAPI 應用程式]
    API --> Text[NVIDIA NIM 或本機 Qwen 文字服務]
    API --> Omni[延遲載入的多模態服務]
    API --> Graph[LangGraph 工作流程]
    Graph --> Perception[感知分析與評分]
    Perception --> Report[報告生成]
    API --> DB[(PostgreSQL)]
    API --> Files[(results/media 與 results)]
    API --> KB[PolyU 資源檢索器]
```

後端啟動時會建立文字服務、對話 Agent、問卷 Agent 與知識檢索器。音訊／影片感知分析使用 `models.multimodal` 選定的 provider，並在第一次需要時延遲載入。`ReportAgent` 會以確定性邏輯整理感知結果，不會呼叫語言模型。主要對話、評估與報告步驟位於 `inference/`，並大多由 LangGraph 協調。

### 主要使用流程

| 流程 | 輸入與處理 | 儲存結果 |
| --- | --- | --- |
| 對話 | `Shallow` 或 `Deep` 對話；結束時執行感知分析與報告生成 | 對話逐字稿、最終報告、分數與感知結果 |
| 文字評估 | 結構化文字反思；文字感知分析與量表評分 | 評估工作階段與報告 |
| 語音評估 | 上傳音訊；以 `ffmpeg` 正規化；多模態感知分析 | 評估工作階段、報告、私有原始音訊檔及其 metadata |
| 影片評估 | 上傳影片與音訊；正規化；多模態感知分析 | 評估工作階段、報告、私有原始媒體檔及其 metadata |
| 問卷路由 | 將問卷回答與偏好傳給 Survey Agent | 路由輸入與結果 |

## 專案目錄

| 路徑 | 用途 |
| --- | --- |
| `app/` | FastAPI 入口、驗證、資料庫設定、ORM 模型、資料持久化與媒體儲存 |
| `inference/` | 模型服務、對話／評估工作流程、問卷、感知分析、報告、評分、驗證、媒體處理與資源檢索 |
| `frontend/tdg-showcase-demo/` | Next.js App Router 前端 |
| `config/config.yaml` | 啟用中的模型路徑、provider、生成長度與媒體分析設定 |
| `prompts/` | 對話、問卷、感知分析與報告流程所用提示詞 |
| `schemas/` | 結構化報告／回饋 schema 與相關工具 |
| `migrations/` | Alembic 資料庫 schema 版本紀錄 |
| `tests/` | 後端 API、工作流程、持久化、驗證、模型與資料驗證測試 |
| `data/knowledge_base/` | 資源檢索使用的知識庫原始資料 |
| `input/` | 本機輸入／範例錄影與資料集；一般啟動應用程式不需要 |
| `models/` | 本機模型權重；不包含於後端映像檔或一般原始碼交付中 |
| `results/` | 生成結果、系統紀錄與私有上傳媒體 |

## API 總覽

啟動後端後，可在 `http://127.0.0.1:8000/docs` 查看互動式 API 文件。除健康檢查外，私有端點都需要有效的登入 Cookie。

| 方法 | 路徑 | 用途 |
| --- | --- | --- |
| `GET` | `/health` | 健康狀態與程序內活躍對話數 |
| `POST` | `/auth/login` | 驗證帳號並設定瀏覽器工作階段 Cookie |
| `POST` | `/auth/logout` | 撤銷目前工作階段並清除 Cookie |
| `GET` | `/auth/me` | 取得目前帳號資訊 |
| `GET` | `/account` | 取得不快取的私有帳號資訊 |
| `POST` | `/account/password` | 修改密碼並撤銷所有既有登入工作階段 |
| `GET` | `/account/export` | 以 JSON 下載目前使用者的已儲存資料 |
| `POST` | `/account/logout-all` | 撤銷目前使用者所有既有登入工作階段 |
| `POST` | `/conversation/start` | 開始 `Shallow` 或 `Deep` 對話 |
| `POST` | `/conversation/message` | 傳送一輪對話內容 |
| `POST` | `/conversation/finish` | 執行感知分析／報告生成並結束即時對話 |
| `GET` | `/conversation/latest-report` | 取得使用者最近一份已儲存的對話報告 |
| `POST` | `/assessment` | 提交文字反思評估 |
| `POST` | `/assessment/voice` | 提交音訊錄音 |
| `POST` | `/assessment/video` | 提交影片與音訊錄音 |
| `GET` | `/sessions/latest` | 取得使用者最近一筆非對話評估工作階段 |
| `POST` | `/survey/routing` | 執行並儲存問卷路由結果 |

目前沒有公開的自助註冊端點，也沒有完整的工作階段歷史查詢端點。即時對話狀態保存在 API 程序記憶體，但對話內容與完成後報告會持久化；後端重新啟動會失去尚未完成的即時對話。多副本部署需要共享工作階段狀態或其他協調機制。評估 API 回傳的 `safetyStatus` 目前是佔位資料，不能視為臨床風險篩檢。

## 環境需求

- Python `3.10.19`（版本固定於 `.python-version`）
- Node.js `20.20.2` 與 npm `10.8.2`（版本固定於 `.nvmrc` 與前端套件資訊）
- PostgreSQL `16`，用於帳號、工作階段與報告持久化
- `ffmpeg`，用於錄音／影片正規化
- 設定路徑下的本機模型檔案；目前 Qwen Omni `8bit` 設定需要 CUDA
- 使用容器時需要 Docker Engine 與 Docker Compose plugin

## 模型與設定

目前文字流程使用 NVIDIA NIM `nvidia/nemotron-3.5-lightning-30b-a3b`；音訊／影片感知使用 NVIDIA NIM `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`。請在 `.env` 設定 `NVIDIA_API_KEY`。若要讓對話模型搜尋網路，另外設定 `TAVILY_API_KEY`；每輪最多搜尋兩次，搜尋來源會以 citations 回傳。未設定此 key 時，對話仍以一般模式運作。Omni NIM 使用 WAV/MP4 data URL，影片會限制為最多 120 秒、每秒 1 格。NVIDIA 文件標示語音輸入僅支援英文；中文／粵語語音尚未驗證，辨識效果可能較不可靠。若需切回本機模型，可在 `config/config.yaml` 將文字 provider 改成 `qwen3`，或將多模態 provider 改成 `qwen_omni`；本機路徑仍保留在設定中。

目前由 `config/config.yaml` 指定模型與推論限制：

| 用途 | 目前設定 | 備註 |
| --- | --- | --- |
| 對話／問卷／文字感知 | NVIDIA NIM `nvidia/nemotron-3.5-lightning-30b-a3b` | 透過 `.env` 的 `NVIDIA_API_KEY` 呼叫 |
| 音訊／影片感知分析 | NVIDIA NIM `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 音訊 WAV、影片 MP4；影片最多 120 秒、2 FPS（最多 256 格）；語音輸入官方僅標示支援英文 |

請從模型發布者下載權重，並把各模型檔案放入設定指定的目錄。專案設定中列出的候選模型：

| 模型 | 模型倉庫 | 本機目錄 |
| --- | --- | --- |
| Qwen3-4B-FP8 | [Qwen/Qwen3-4B-FP8](https://huggingface.co/Qwen/Qwen3-4B-FP8) | `models/Qwen3-4B-FP8` |
| Qwen2.5-Omni-3B | [Qwen/Qwen2.5-Omni-3B](https://huggingface.co/Qwen/Qwen2.5-Omni-3B) | `models/Qwen2.5-Omni-3B` |
| MiniCPM-o-4_5-BNB-Int4 | [ericleigh007/MiniCPM-o-4_5-BNB-Int4](https://huggingface.co/ericleigh007/MiniCPM-o-4_5-BNB-Int4) | `models/MiniCPM-o-4_5-BNB-Int4` |

如需更換 provider、路徑、生成長度或媒體限制，請修改 `config/config.yaml`。`requirements-models.txt` 提供本機多模態工具套件。每個上傳檔案上限為 250 MB，Nemotron Omni 會再將影片限制在 120 秒、以 2 FPS 取樣，最多 256 格。NVIDIA 文件標示語音輸入僅支援英文。本機 Qwen Omni 8-bit 回退模式需要 CUDA；已提交的 Dockerfile 使用 CPU 版 PyTorch，若要使用此回退模式，需改用支援 CUDA 的映像與相容依賴。

## 本機開發

### 1. 安裝後端套件

建立並啟用 Python 3.10.19 環境，在專案根目錄執行：

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
# 本機語音／影片推論工具需要：
python -m pip install -r requirements-models.txt
```

安裝上述模型檔案。若使用 CUDA，請安裝與主機 CUDA driver 及所選模型相容的 PyTorch 版本。

### 2. 啟動 PostgreSQL 並執行遷移

建立本機環境檔，並設定非預設的本機資料庫密碼：

```bash
cp .env.example .env
```

啟動資料庫、載入環境變數並套用 schema 遷移：

```bash
set -a && . ./.env && set +a
DB_HOST=127.0.0.1 docker compose up -d database
DB_HOST=127.0.0.1 alembic upgrade head
```

本機執行 API 時請設定 `DB_HOST=127.0.0.1`；Compose 會自動將後端容器的 `DB_HOST` 設為 `database`。

### 3. 建立開發帳號

系統刻意沒有公開自助註冊 API。僅供本機開發時，請在 `.env` 設定 `APP_ENV=development` 與 `DEV_TEST_USER_EMAIL`，再執行：

```bash
set -a && . ./.env && set +a
DB_HOST=127.0.0.1 python -m app.seed_test_user
DB_HOST=127.0.0.1 python -m app.set_test_user_password
```

設定密碼的工具會互動式提示輸入。正式環境不可啟用開發帳號設定流程。

### 試用帳號與首次改密（不需郵件伺服器）

部署新版後先執行 `docker compose exec backend alembic upgrade head`，加入臨時密碼欄位、管理員權限及操作紀錄表；既有帳號維持原有登入方式，**不會自動升級為管理員**。沒有公開註冊 API，也不需 SMTP 或邀請連結。

```bash
# 建立新試用帳號，成功後在目前終端顯示隨機臨時密碼
docker compose exec backend python -m app.manage_user create participant@example.edu
# 忘記或過期：明確重設。保留帳號資料，但取代舊密碼並撤銷所有登入
docker compose exec backend python -m app.manage_user reset participant@example.edu
```

本機執行時先載入 `.env`，再使用 `DB_HOST=127.0.0.1 python -m app.manage_user create participant@example.edu`。`create` 拒絕覆蓋既有帳號，`reset` 拒絕不存在或已停用的帳號。每次產生不同的高強度隨機密碼，有效期 48 小時，資料庫僅保存 Argon2 雜湊。

管理員核實參與者身分後，透過學校認可的私人渠道提供網址、Email 及臨時密碼。**命令輸出包含明文憑證，勿重導到日誌、共享檔案、群組聊天或版本控制，也不要在錄製／共享的終端執行。**命令只有在資料庫提交成功後才顯示密碼；若憑證遺失，使用 `reset` 重新產生。發生不確定的資料庫失敗時，先確認帳號狀態再重設，不會輸出 SQL 參數。

使用者以臨時密碼在 `/login` 登入後會前往 `/change-password`。後端只容許取得最低限度的登入身分、修改密碼及登出；對話、問卷、評估、帳號資料／匯出等 API 都回傳 HTTP 403，直到改密完成。臨時密碼及其登入均受 48 小時有效期約束，過期回傳 HTTP 401，須請管理員重設。新密碼須為不同的 6 至 128 字元；成功後清除首次改密要求，撤銷所有登入並要求以新密碼重新登入。管理員重設不會刪除既有研究資料，也不能取消已在處理中的請求。

伺服器端限制不能清除其他分頁先前已載入的資料。試用仍需 HTTPS、校內／VPN 控制、入口登入限流、保密交付及適用的 ITS／研究同意安排；臨時密碼功能不代表已完成這些要求。

測試：`python -m pytest -q tests/test_temporary_passwords.py`。可選擇以 `TEMP_PASSWORD_TEST_POSTGRES_URL` 指向**測試用 PostgreSQL**重跑；測試會建立與清除隨機 schema，需要建立 schema 的權限，請勿使用正式環境憑證。

#### 網頁管理後台與 CSV 批次開戶

具有主機／Docker 權限的維運人員，只需在遷移完成後首次建立一個**新**管理員帳號：

```bash
docker compose exec backend python -m app.manage_user create admin@polyu.edu.hk --admin
```

命令會在該部署設定的資料庫建立帳號，並顯示 48 小時有效的隨機臨時密碼；沒有內建管理員密碼，也不會單憑 Email 自動授權。若帳號已存在則拒絕覆蓋。`--admin` 只適用於 `create`；`reset` 保留既有角色。管理員忘記密碼須由維運人員使用 CLI 重設，網頁不提供管理員授權或重設功能。管理員首次登入仍須改密並重新登入，之後自動進入 `/admin/users`。

日常批次開戶只需瀏覽器：

1. 用 Excel 等工具準備 **UTF-8 CSV**，只有一個名為 `email` 的欄位，每列一個參與者 Email。
2. 在 `/admin/users` 上傳並預覽。每檔上限 **500 筆／128 KiB**，可一次處理 300 人。預覽列出無效、重複及既有帳號，不會產生密碼。
3. 確認建立。每位新參與者取得不同的隨機臨時密碼，**不具管理員權限**；既有帳號、密碼與研究資料不變，重複匯入也不會覆蓋。
4. 立即下載結果 CSV。明文憑證只留在目前頁面的記憶體，不寫入瀏覽器儲存區或伺服器可重複下載的檔案。重新整理／離開後便無法取回；頁面會在瀏覽器卸載前提醒，但不能保證攔截所有導覽。下載不會延長 48 小時有效期。公式樣式的 CSV 欄位會加上保護用單引號，該前綴不是 Email 的一部分；產生的密碼以字母開頭，不需轉換即可安全匯出至試算表。
5. 確認下載成功後再清除結果。核實身分後，逐一私下交付各自的憑證；妥善保管檔案，交付後刪除，不能把整份發給參與者。若無法在 48 小時內完成交付，請分批開戶。

後台亦提供需單獨確認的**單一參與者密碼重設**，處理遺失／過期憑證：撤銷該使用者所有登入、保留資料，並提供新的可下載憑證。不可透過此 API 重設停用帳號或管理員。

建立帳號與不含憑證的稽核紀錄在同一交易提交；紀錄包含操作者 ID、時間、類型及筆數，頁面顯示所有管理員最近 20 次操作。回應使用 `Cache-Control: no-store`，資料庫及應用程式日誌不儲存明文密碼。若提交成功但網路中斷，不能重新下載原密碼：先重新預覽／匯入，既有帳號會跳過；需要時明確重設該參與者。不要自動重試密碼重設請求。

每個後端程序同時只處理一項匯入／重設，忙碌時回傳 HTTP 429 與 `Retry-After`。密碼依序雜湊以限制記憶體，與 AI 工作容量分開；維持既有單 worker 部署。所有管理 API 均在後端檢查有效管理員身分及首次改密狀態，不依賴前端隱藏頁面；管理員角色不會開放其他使用者的心理健康紀錄。

測試：`python -m pytest -q tests/test_admin_accounts.py tests/test_temporary_passwords.py`。`TEMP_PASSWORD_TEST_POSTGRES_URL` 亦可讓管理 API 測試使用隔離的 PostgreSQL schema。300 帳號測試使用真實密碼雜湊，驗證憑證唯一性、重試不改密、角色隔離與首次改密限制。

### 4. 啟動後端

每次啟動本機應用程式時，都要先確認 PostgreSQL 正在執行。若資料庫已停止，請在專案根目錄執行以下命令；若容器已啟動，重複執行也不會清除資料：

```bash
docker compose up -d database
docker compose ps
```

等到 `database` 狀態顯示 `healthy`，並在使用應用程式期間保持它運行。接著在另一個終端機的專案根目錄啟動後端：

```bash
set -a && . ./.env && set +a
export DB_HOST=127.0.0.1
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

等待 `Application startup complete`，再以 `curl http://127.0.0.1:8000/health` 確認服務。後端啟動完成前必須能存取設定中的文字模型。

### 5. 啟動前端

在第二個終端機執行：

```bash
cd frontend/tdg-showcase-demo
npm ci
npm run dev
```

開啟 `http://localhost:3000`。對話頁面是 `/companion`；其他路由包括 `/login`、`/welcome`、`/experience`、`/survey-intro`、`/survey`、`/assessment`、`/report` 與 `/memory`。瀏覽器會呼叫同源 `/api`，再由 Next.js server 代理至 `BACKEND_API_URL`（本機預設 `http://127.0.0.1:8000`），因此瀏覽器不需要另外轉發後端埠號。

## Docker Compose

Compose 會啟動 PostgreSQL、API 與前端。模型目錄以唯讀方式掛載到後端；結果寫入專案的 `results/` 目錄。

```bash
cp .env.example .env
# 編輯 .env，將 DB_PASSWORD 換成本機專用密碼。
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

開啟 `http://localhost:3000`。目前 Compose／Docker 設定使用 NVIDIA NIM 執行文字與多模態推論，這些 provider 不需要本機推論 GPU。若切回本機 Qwen Omni 8-bit，必須自行設定相容的 CUDA runtime 與映像。Compose 會在 Docker 網路內將前端代理目標設為 `http://backend:8000`。

### 併發與容量

- 先使用**單一後端容器及單一 Uvicorn worker**。即時對話狀態和容量限制都只存在各自的程序中，增加 workers／容器不會共享狀態或全域限制；後端重啟也不能恢復未完成的對話。
- 對話訊息與結束、問卷路由及文字／語音／影片評估共用容量限制。預設最多同時執行 4 個工作，另容許 10 個等待，最多等待 120 秒；等待不保證先到先服務。這些是起始設定，不代表供應商支援此併發或保證 10 人的回應時間。
- 佇列滿或等待逾時會回傳 HTTP 503 及 `Retry-After`，使用者可稍後重試；已開始的請求若在瀏覽器逾時，後端仍可能繼續執行，不應盲目重複提交。文字評估失敗時會顯示錯誤並保留頁面，不再建立示範報告冒充成功結果。
- 容量記錄包含等待和執行時間，不包含使用者輸入。調整設定前，請以測試帳號和非敏感資料在目標主機測量 10 人混合負載，檢查成功率、排隊／端到端延遲、NIM 限額與錯誤、CPU、記憶體及磁碟使用。`tests/test_concurrent_capacity.py` 使用模擬推論和 SQLite，不能取代實際供應商與 PostgreSQL 壓測。
- 若改成本機模型，本機推論會在各模型服務內序列化；GPU 顯存、模型效能及工作混合仍須另行測試。

### 手動備份與還原驗證

在 **Linux Docker 主機**的專案目錄執行 `python3 scripts/backup.py`。需要 Python 3.10+ 及 Docker Compose 操作權限；PostgreSQL 工具使用容器內版本，不需另裝主機 PostgreSQL client 或 Python 套件。工具讀取部署使用的 Compose 設定及 `.env`。非預設部署可在子命令**之前**指定 `--project-directory`、`--compose-file`、`--project-name`。

**備份範圍：** PostgreSQL custom-format dump（包含帳號、登入紀錄、報告及遷移紀錄）、完整私有媒體目錄，以及記錄資料表筆數、遷移版本與 SHA-256 的 manifest。媒體目錄由 backend 的 bind mount 與 `MEDIA_STORAGE_DIR` 定位，預設 `/app/results/media`；若使用 named volume，會明確拒絕而非漏備份。**不包含** `.env`、API key、模型權重、系統日誌、僅存瀏覽器的草稿或記憶體中的即時對話狀態；設定檔須另外安全保管。

#### 1. 建立一致性備份

```bash
python3 scripts/backup.py backup --output /srv/mywellbeing-backups
```

資料庫須已啟動。命令先記錄哪些應用服務正在運行，停止這些 backend／frontend（最多等待 120 秒讓請求結束），備份資料庫及媒體，再只重啟原本運行的服務，並檢查已設定的容器健康狀態。**請安排並通知維護時段：進行中的 AI 對話可能中斷，重啟後不能接續。** 備份期間不能有其他應用實例、外部資料庫／媒體寫入者；資料庫容器本身不會停止。

成功後會顯示完整目錄，例如 `/srv/mywellbeing-backups/backup-YYYYMMDDTHHMMSSZ-ID`。備份目錄權限為 `700`、檔案為 `600`；既有輸出目錄必須已限制權限。失敗的快照留在明確標記的隱藏 `.partial` 目錄供檢查，不會回報完成，也不會自動刪除舊備份。一般錯誤或 Ctrl-C 時會嘗試恢復原本運行的服務；主機當機或強制殺掉程序則無法保證重啟，中斷後請檢查 `docker compose ps`。

#### 2. 真正還原到隔離環境驗證

將下列範例目錄改成上一步實際顯示的路徑：

```bash
BACKUP=/srv/mywellbeing-backups/backup-YYYYMMDDTHHMMSSZ-ID
python3 scripts/backup.py verify "$BACKUP" --scratch /srv/mywellbeing-restore-scratch
```

工具先檢查兩個備份檔的雜湊、安全解開媒體，再啟動**無網路、無對外 port 的一次性 PostgreSQL 容器**，實際執行 `pg_restore --exit-on-error`。比對還原後 public schema 的資料表筆數與 Alembic 版本，並逐一檢查資料庫引用的媒體是否存在、大小及 SHA-256 是否一致；失敗會以非零狀態結束。`verify` **不修改來源資料庫、登入或運行中的應用**。

完成後清除一次性容器／匿名資料卷及解壓暫存。需預留足夠磁碟空間放備份、還原資料庫及解壓媒體；執行者必須能讀取私有來源檔案，還原檔案的擁有者也須允許 backend 存取。測試容器使用部署設定的 database image，請保持 PostgreSQL 主版本相容。只還原可信備份：SQL dump 會執行 SQL，雜湊可偵測損壞，不能證明未遭惡意竄改。

#### 3. 實際災難還原：僅允許空白目標

準備**全新的還原部署／資料庫**，最好在另一台主機，使用預期的 Compose 設定及相同／相容的程式版本。不要先執行 Alembic 建表。工具刻意不支援覆蓋既有資料庫／媒體，也不會刪除資料庫或既有部署資料卷。

```bash
docker compose up -d database
docker compose stop backend frontend
python3 scripts/backup.py restore "$BACKUP" \
  --scratch /srv/mywellbeing-restore-scratch --confirm-empty-target
```

`restore` 要求前後端均已停止、資料庫 public schema 為空、媒體目錄不存在或為空。先完成一次隔離還原驗證，**才開始寫入目標**；資料庫以單一交易還原，再複製／驗證媒體，最後撤銷所有還原的登入工作階段。使用者須重新登入；帳號與密碼雜湊回到快照當時，快照之後的帳號／密碼變更不會保留。管理員／參與者忘記密碼仍可使用既有 CLI 重設。

成功後刻意保持服務停止。先檢查結果；若需補上之後的遷移，可執行 `docker compose run --rm --no-deps backend alembic upgrade head`，再啟動並檢查 `/health`、實際登入及報告讀取：

```bash
docker compose up -d backend frontend
docker compose ps
```

資料庫與檔案系統無法共用同一交易。若實際還原在寫入後失敗，請保持服務停止；目標可能處於部分還原狀態。保留原始備份，查明原因後只對新的空白目標重試，不能盲目重跑或刪除已有資料的目標。

**營運邊界：**目前只提供手動工具，**不安裝排程、不自動刪除舊備份、不自動傳送異地副本**。備份含敏感資料，腳本**不提供加密**；應放在限制存取的加密儲存空間，再透過認可方式保存加密的異地副本，同一顆硬碟的另一個資料夾不能防止硬碟損壞。不要放公開／共享目錄、Git 或上傳第三方服務。備份頻率與保留期限須另行確定。

驗證命令：

```bash
python -m pytest -q tests/test_backup.py
# 可選：真正使用 PostgreSQL／Docker，只建立並清除隔離測試資源
BACKUP_TEST_DOCKER=1 python -m pytest -q tests/test_backup.py
```

整合測試使用真實 CLI 及完整 migration，驗證備份權限、隔離驗證不改動來源、空白目標還原、帳號／密碼／報告／逐字稿／媒體保留、撤銷舊登入及拒絕損壞備份；不呼叫 AI provider，也不使用部署中的資料庫。

## 環境變數

| 變數 | 用途 |
| --- | --- |
| `DB_NAME`、`DB_USER`、`DB_PASSWORD` | PostgreSQL 資料庫設定；請使用強密碼 |
| `DB_HOST`、`DB_PORT` | 資料庫位址（本機為 `127.0.0.1`，Compose 為 `database`） |
| `APP_ENV` | 執行環境；development 模式會放寬本機 HTTP 的安全 Cookie 設定 |
| `DEV_TEST_USER_EMAIL` | 僅供開發帳號設定工具使用的電子郵件 |
| `CORS_ORIGINS` | 以逗號分隔的前端可信任來源 |
| `BACKEND_API_URL` | Next.js `/api/*` server-side 代理使用的後端網址；本機預設 `http://127.0.0.1:8000` |
| `MEDIA_STORAGE_DIR` | 可選，覆寫原始上傳媒體的儲存目錄 |
| `MYWELLBEING_SYSTEM_LOG` | 可選，覆寫後端系統／工作流程紀錄路徑 |
| `SURVEY_MODEL_PATH`、`SURVEY_MODEL_BACKEND` | Survey Agent 單獨執行時可選的模型路徑／後端覆寫值 |
| `AI_MAX_ACTIVE` | 每個後端程序同時執行的 AI 工作上限，預設 4，須至少為 1 |
| `AI_MAX_QUEUED` | 每個程序最多等待的 AI 工作數，預設 10，可設為 0 |
| `AI_QUEUE_TIMEOUT_SECONDS` | 等待可用工作位置的最長秒數，預設 120，須大於 0 |

## 資料、隱私與安全

- 密碼以 Argon2id 雜湊驗證。瀏覽器取得有效期 14 天的 `HttpOnly`、`SameSite=Lax` Cookie；正式環境會設定 `Secure`。資料庫只儲存隨機工作階段 token 的雜湊，不儲存 token 本身。
- 已驗證的對話、問卷與評估請求會限制在目前登入使用者的資料範圍。`DEV_TEST_USER_EMAIL` 不會被 API 用來指派資料所有權。
- 原始語音／影片預設儲存在 `results/media/<session-id>/` 私有檔案中。PostgreSQL 記錄所有權、媒體用途、內容類型、位元組大小、SHA-256 與儲存 key。分析用暫存正規化檔案處理後會刪除。媒體不會以靜態網站內容公開。
- 報告、對話逐字稿與錄音可能包含高度敏感的個人資訊。正式或真實使用前，需建立同意、存取控制、保留／刪除、靜態加密、備份、事件應變與營運監控政策。請妥善保護 `.env`、模型檔案、紀錄與 `results/`。
- 本系統是實驗性心理健康支持工具。模型輸出可能錯誤或不完整；它不是診斷、治療建議、緊急服務或經驗證的風險評估工具。

## 測試與 CI

執行後端測試：

```bash
python -m pytest -q
```

前端檢查（與 CI 相同）：

```bash
cd frontend/tdg-showcase-demo
npm ci
npx tsc --noEmit
npm run lint
npm run build
```

GitHub Actions 會在推送到 `main`／`master` 及 Pull Request 時執行後端測試，以及前端型別、lint 與正式建置檢查。版本發布流程也會重用這些檢查，通過後才發布及部署。測試使用 mock／單元測試路徑，不必下載正式模型權重。

後端 CI runner 固定使用 Ubuntu 24.04，以相容於 `actions/setup-python` 使用的 Python 3.10.19 建置版本。

## 映像發布

推送如 `v0.2.0` 的版本標籤會觸發 `.github/workflows/publish-images.yml`：先執行 CI 檢查，通過後建置並將後端與前端映像發布到 GHCR（版本與 `latest` 標籤），再把該版本部署至正式伺服器。

請在 GitHub Actions 建立名為 `production` 的 environment，並設定以下 secrets：

| Secret | 值 |
| --- | --- |
| `DEPLOY_HOST` | 伺服器主機名稱或 IP 位址 |
| `DEPLOY_USER` | 有部署權限的 SSH 帳號 |
| `DEPLOY_SSH_KEY` | 該帳號使用的 SSH 私鑰 |
| `DEPLOY_KNOWN_HOSTS` | 已驗證的伺服器 SSH host-key 行 |
| `DEPLOY_PATH` | Compose 部署目錄的絕對路徑 |

伺服器需安裝 Docker Compose，並在部署目錄準備可寫入、含正式環境設定（例如 `DB_PASSWORD`）的 `.env`，以及 Compose bind mount 所需的 `models/`、`results/` 目錄。請先在伺服器以具備 `read:packages` 權限的 token 登入 GHCR 一次（`docker login ghcr.io`）。工作流程會將 repository 的 `docker-compose.yml` 複製至 `DEPLOY_PATH`、拉取指定版本映像、執行 `alembic upgrade head`、將部署版本寫入 `.env` 的 `IMAGE_TAG`，再不重新建置映像而重啟服務。資料庫與應用程式密鑰請留在伺服器，不要放入 GitHub Actions secrets，除非部署本身確實需要。

## 目前限制

- 即時對話狀態只存在後端程序記憶體，後端重啟後無法復原。
- 沒有公開註冊路由或一般歷史工作階段瀏覽 API；目前 API／介面只提供最新報告與最新評估的讀取。
- Memory 頁面在對應的驗證 API 完成前會顯示示範 fallback 內容。
- 切回本機 Qwen Omni 8-bit 時需要 CUDA；已提交的後端映像安裝的是 CPU 版 PyTorch。
- 評估路由回傳的安全狀態物件是佔位資料，不是臨床篩檢。