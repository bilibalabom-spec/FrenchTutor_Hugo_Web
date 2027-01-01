# Hugo — Atelier de Français（Vercel 網頁版）

專為公開／親友分享設計的 **全法語有聲 AI 家教網頁版**（FastAPI Serverless + 單頁前端，可直接推送至 GitHub 並一鍵部署至 Vercel）。

## 核心特色
- **10 課奇偶主線完整收錄**：5 課文學口語閱讀（Lesson 1、3、5、7、9）＋ 5 課法國文化 YouTube 串流與校對逐字稿備援（Lesson 2 地理、4 美食、6 路易十四、8 法國大區、10 *Les feuilles mortes* 香頌）。
- **5 組神經網路法語語音（預設輕柔中音女聲 Vivienne）**：雲端純記憶體串流合成，支援自然與慢速雙速帶讀，無須本機快取寫檔。
- **5～10 秒逐句呼吸闖關＋四步口說閉環**：開麥克風說法語 → 1～2 秒全法語修正 → 老師慢速帶讀 → 再發音複驗過關。
- **💬 舉手問 Hugo**：滑鼠雙擊課文任一單字、打字或語音發問，立即結合當前句型給出法語語音解說、例句與白話繁中釋義。
- **全法語測驗模式（Quiz Mode）**：3 題情境口說測驗、交卷前保持安靜、交卷後逐題修正與再發音複驗。
- **免資料庫多人獨立使用**：每位使用者的進度、生字筆記、測驗紀錄與自填 API Key 皆安全保存在各自瀏覽器的 `localStorage`，支援一鍵匯出 `.md` 筆記。

---

## 三步驟部署到 Vercel

### 1. 上傳到 GitHub
將本資料夾（`FrenchTutor_Hugo_Web`）推上你的 GitHub 儲存庫。
> 💡 **版權與隱私提醒**：本專案不含原書 PDF 與 130 MB 有聲書 MP3；若僅供親友使用，建議將 GitHub 儲存庫設為 **Private**（Vercel 一樣可免費部署 Private Repo）。

### 2. 連接 Vercel 部署
1. 登入 [Vercel](https://vercel.com) → **Add New Project** → 選擇剛剛的 GitHub Repo。
2. Framework Preset 保持預設（Vercel 會自動偵測 `vercel.json`、`public/` 與 `api/index.py`）。
3. 點擊 **Deploy**，約 1 分鐘即可取得專屬 HTTPS 網址（手機與電腦皆可直接開麥克風練習！）。

### 3. 金鑰使用方式（兩種安全模式）
- **模式 A｜每人自帶免費金鑰（BYOK，預設推薦、0 成本）**：
  - 不需在 Vercel 設定任何環境變數。每位使用者打開網頁後，點右上角 **「⚙ 設定 Gemini API Key」** 貼上自己於 [Google AI Studio](https://aistudio.google.com/api-keys) 申請的免費金鑰（僅存於對方瀏覽器 `localStorage`，伺服器不留存）。
- **模式 B｜站長共用額度＋通關密語（適合少數親友免填 Key）**：
  - 到 Vercel 專案的 **Settings → Environment Variables** 新增：
    - `GEMINI_API_KEY`：你的 Gemini API Key
    - `APP_ACCESS_CODE`：自訂一組邀請碼（例如 `hugo2027`）
  - 親友在網頁右上角輸入邀請碼即可直接使用，避免網址外流被路人消耗額度。
