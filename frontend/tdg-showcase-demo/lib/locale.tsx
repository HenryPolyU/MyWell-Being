"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode
} from "react";

export type Locale = "en" | "zh-TW";

const localeStorageKey = "tdg-mirror-locale";

const translations: Record<string, string> = {
  "TDG Wellbeing Mirror": "教學發展項目・心靈之鏡",
  Experience: "體驗",
  "A space to return to": "一個可以回來的空間",
  "Welcome back": "歡迎回來",
  "Enter your details to sign in.": "請輸入登入資料。",
  "Unable to sign in. Please try again.": "無法登入，請再試一次。",
  "Could not verify the signed-in account.": "無法確認登入帳戶。",
  "Back to the Wellbeing Mirror experience": "返回教學發展項目・心靈之鏡體驗頁",
  "Enter your email": "輸入電郵地址",
  Password: "密碼",
  "Enter your password": "輸入密碼",
  "Hide password": "隱藏密碼",
  "Show password": "顯示密碼",
  "Signing in...": "正在登入...",
  "Sign in": "登入",
  "Before you begin": "開始之前",
  "Choose how you would like to start.": "選擇你想如何開始。",
  "A short survey can help us understand what kind of support feels right for you. You can also skip it and continue anytime.":
    "簡短問卷有助了解你期望獲得哪方面的支援。你亦可略過問卷，隨時繼續。",
  "Take the survey": "填寫問卷",
  "Share what you are looking for and what approach may feel supportive.":
    "分享你希望獲得的協助，以及你認為較適合自己的方式。",
  "Begin survey": "開始問卷",
  "Skip for now": "暫時略過",
  "Go straight to the reflection and companion modes.": "直接前往反思及陪伴對話。",
  Continue: "繼續",
  "This optional survey is for reflection and support preferences. It is not a diagnosis or a substitute for professional care.":
    "此問卷可供自選，用於自我反思及了解支援偏好。問卷並非診斷，亦不能取代專業輔導服務。",
  "Start an Assessment": "開始自我評估",
  "Choose video, voice, or text for a guided reflection.": "選擇短片、語音或文字，進行引導式反思。",
  "Continue with Companion": "前往陪伴對話",
  "Talk, reflect, and gently explore patterns over time.": "透過對話與反思，逐步探索長期模式。",
  "Track Your Emotions": "追蹤情緒",
  "Log daily moods and discover patterns over time.": "記錄每日心情，了解長期變化。",
  Configuration: "設定",
  "Manage your account, privacy, and signed-in devices.": "管理帳戶、私隱及已登入的裝置。",
  "A quiet mirror for understanding yourself over time.": "一面安靜的鏡子，陪你逐步了解自己。",
  "Simple on the surface. Deeper patterns can emerge when you are ready.":
    "從簡單開始；當你準備好時，更深層的模式也會逐漸浮現。",
  Enter: "進入",
  "Your space, your choices": "你的空間，由你選擇",
  "Back to modes": "返回模式選單",
  "Back to start options": "返回開始選項",
  Back: "返回",
  "Manage your account, protect your privacy, and choose where you stay signed in.":
    "管理帳戶、保障私隱，並選擇要保持登入的裝置。",
  "Language": "語言",
  "Choose the language used across the app.": "選擇應用程式的顯示語言。",
  English: "English",
  "Traditional Chinese": "繁體中文",
  "Account & password": "帳戶及密碼",
  "Privacy & data": "私隱及資料",
  "Signed-in devices": "已登入的裝置",
  "Your account": "你的帳戶",
  "Member since": "加入日期",
  "Configuration sections": "設定項目",
  "Sign in to manage your account.": "登入以管理帳戶。",
  "Your session has ended. Please sign in again.": "登入時段已結束，請重新登入。",
  "Sign in to manage your account": "登入以管理帳戶",
  "Unable to load your account.": "未能載入帳戶資料。",
  "Loading your account...": "正在載入帳戶資料…",
  "Retry loading account": "重新載入帳戶資料",
  "Email changes are not available in this version.": "此版本未有提供更改電郵地址的功能。",
  "Sign-in email": "登入電郵地址",
  "Change password": "修改密碼",
  "Current password": "目前密碼",
  "New password": "新密碼",
  "Confirm new password": "確認新密碼",
  "Use 6 to 128 characters. Changing your password signs out every device, including this one.":
    "密碼須為 6 至 128 個字元。更改密碼後，所有裝置（包括此裝置）都會登出。",
  "Updating password...": "正在更新密碼...",
  "Update password": "更新密碼",
  "The new passwords do not match.": "兩次輸入的新密碼不相符。",
  "New password must contain 6 to 128 characters.": "新密碼須為 6 至 128 個字元。",
  "Password updated. All devices are signed out. Sign in with your new password.":
    "密碼已更新，所有裝置均已登出。請使用新密碼重新登入。",
  "Unable to change password.": "無法修改密碼。",
  "Unable to change password. Please try again.": "無法修改密碼，請再試一次。",
  "Unable to sign out all devices.": "無法將所有裝置登出。",
  "Take a copy of your data": "下載你的資料副本",
  "Download your saved sessions, reports, emotions, memory items and media metadata as JSON. Original recordings, passwords and sign-in tokens are not included.":
    "以 JSON 格式下載已儲存的對話、報告、情緒記錄、記憶項目及媒體資料。檔案不包括原始錄音、密碼或登入權杖。",
  "The file contains private reflections. Store it securely.": "檔案包含私人反思內容，請妥善保管。",
  "Preparing export...": "正在準備匯出…",
  "Download my data": "下載我的資料",
  "Your export is ready. Check your browser downloads and store the file securely.":
    "資料已匯出。請在瀏覽器的下載項目中查看，並妥善保管檔案。",
  "Clear browser data": "清除瀏覽器資料",
  "Remove this app's local drafts, cached reports and demo state. Server records, downloaded files and your sign-in cookie stay unchanged. Other open tabs may still hold data.":
    "移除此應用程式在本地儲存的草稿、快取報告及示範狀態。伺服器記錄、已下載檔案及登入 Cookie 不受影響；其他已開啟的分頁仍可能保留資料。",
  "Unsaved local drafts cannot be recovered. Clear them now?": "未儲存的本地草稿無法復原。確定要清除嗎？",
  "Confirm clear": "確認清除",
  Cancel: "取消",
  "Revoke every current sign-in session for your account. Each device will need to sign in again. This does not delete saved reflections or reports.":
    "撤銷帳戶目前所有登入時段。每部裝置都需要重新登入。此操作不會刪除已儲存的反思或報告。",
  "Sign out all devices": "登出所有裝置",
  "Sign out all devices?": "確定要登出所有裝置嗎？",
  "Every device will need to sign in again. Your saved data will remain unchanged.":
    "所有裝置都需要重新登入。已儲存的資料不會變更。",
  "Confirm sign out": "確認登出",
  "All devices, including this one, are signed out.": "所有裝置（包括此裝置）均已登出。",
  "You are signed out, but browser storage could not be cleared. Clear this site's storage in your browser settings.":
    "你已登出，但未能清除瀏覽器儲存資料。請在瀏覽器設定中清除此網站的資料。",
  "This field is required.": "此欄位為必填。",
  "Use at least 6 characters.": "請至少輸入 6 個字元。",
  "Use no more than 128 characters.": "請勿超過 128 個字元。",
  "Password updated": "密碼已更新",
  "Choose your own password": "設定個人密碼",
  "All devices are signed out. Sign in again with your new password to use the platform.":
    "所有裝置均已登出。請使用新密碼重新登入以使用平台。",
  "Sign in first. If your temporary password has expired, ask the research team for a new one.":
    "請先登入。若臨時密碼已過期，請聯絡研究團隊重新設定。",
  "Continue to sign in": "前往登入",
  "Current / temporary password": "目前／臨時密碼",
  "Use 6 to 128 characters, different from your temporary password.":
    "密碼長度須為 6 至 128 個字元，且不可與臨時密碼相同。",
  "Checking your sign-in...": "正在確認登入狀態…",
  "Please wait...": "請稍候...",
  "Unable to check your sign-in.": "未能確認登入狀態。",
  "Unable to sign out.": "無法登出。",
  "Sign out": "登出",
  "Logging out...": "正在登出...",
  "Log out": "登出",
  "Local backend connected": "本地後端服務已連線",
  "Fallback mode": "備援模式",
  "Demo details": "示範模式說明",
  "Data source": "資料來源",
  "Active sessions": "進行中的對話",
  "Current companion mode": "目前對話模式",
  "Backend": "後端",
  Connected: "已連線",
  Unavailable: "無法使用",
  "Light check-in": "簡短近況檢視",
  "Stay near the surface and choose one manageable next step.": "聚焦眼前的狀況，並選擇一個可行的小步驟。",
  "Pattern exploration": "探索反覆出現的模式",
  "Look beneath the event and notice what may be repeating.": "從事件出發，辨識可能反覆出現的模式。",
  Deep: "深度反思",
  "Safety check": "安全確認",
  "Optional survey": "自選問卷",
  "Counselling approach fit": "輔導取向及需要評估",
  "Rate how much each statement fits you right now, then share the kind of support you prefer. There are no right or wrong answers.":
    "請評估每項描述與你現時情況的相符程度，並分享你偏好的支援方式。答案沒有對錯之分。",
  "What has been on your mind?": "最近有甚麼事情令你掛心？",
  "Rating scale: 0 = Not at all, 4 = Very much": "評分方式：0＝完全不符合，4＝非常符合",
  "What kind of support feels right?": "你覺得哪種支援方式較適合自己？",
  "Choose the option that feels closer to what you want.": "請選擇較符合你期待的選項。",
  "Share as much or as little as you like. (Optional)": "可依意願填寫，亦可留空。",
  "Your answers are sent securely to the local SurveyAgent for routing. This is not a diagnosis.":
    "你的回答會以安全方式傳送至本地問卷分析服務，以整理建議方向。此問卷並非診斷。",
  "Checking your safety response…": "正在確認你的安全狀況…",
  "Back to safety check": "返回安全檢查",
  "Skip survey": "略過問卷",
  "CBT + ACT/PPI sample loaded.": "已載入認知行為與接納承諾取向範例。",
  "Could not load the sample. Please try again.": "無法載入範例，請再試一次。",
  "Could not load sample answers": "無法載入範例答案",
  "Routing…": "正在分析回答…",
  "Thank you for sharing.": "感謝你的分享。",
  "Your preferences are saved for this browser session. Continue to choose a reflection or companion mode.":
    "你的偏好已暫存於本次瀏覽期間。接下來可選擇反思或陪伴對話模式。",
  "Finish survey": "完成問卷",
  "therapy_blend": "輔導取向組合",
  "Therapeutic approach": "輔導取向",
  "The SurveyAgent returned no therapy blend.": "問卷分析服務未能提供輔導取向組合。",
  "Continue to modes": "前往功能選單",
  Action: "建議行動",
  EMERGENCY_REFERRAL: "建議立即尋求支援",
  USER_SELECTION: "依照你的選擇",
  CONTINUE: "繼續探索",
  "Cognitive Behavioral Therapy (CBT)": "認知行為治療（CBT）",
  "Behavioral Activation / Motivational Interviewing (BA / MI)": "行為活化／動機式晤談（BA／MI）",
  "Dialectical Behavior Therapy Skills (DBT)": "辯證行為治療技巧（DBT）",
  "Interpersonal Psychotherapy / Solution-Focused Brief Therapy (IPT / SFBT)":
    "人際心理治療／焦點解決短期治療（IPT／SFBT）",
  "Acceptance and Commitment Therapy / Positive Psychology (ACT / PPI)":
    "接納與承諾治療／正向心理學（ACT／PPI）",
  "Immediate safety risk detected in open response; emergency referral and safety clarification are required before therapy routing.":
    "開放式回答顯示可能存在即時安全風險；在提供輔導取向建議前，須先確認安全狀況並轉介緊急支援。",
  "From what you shared, it may help to first focus on practical ways to steady intense feelings and feel safer before exploring anything else.":
    "根據你的分享，建議先著重實用的情緒穩定方法及安全感，再進一步探索其他議題。",
  "I don't have enough information yet to suggest a direction, so we can start with what feels most important to you and take it one step at a time.":
    "目前資料尚不足以提出明確方向。可以先從你最重視的議題開始，逐步探索。",
  "From what you shared, it may be helpful to begin with one approach that fits your current concerns, while keeping another option available if your needs change.":
    "根據你的分享，可先從符合目前需求的取向開始；若需要改變，之後也可再考慮其他方式。",
  "Your responses suggest that safety may need attention right now. Please reach out to a qualified professional or someone you trust, and contact local emergency support if you may be in immediate danger.":
    "你的回答顯示目前可能需要優先關注安全。請聯絡合資格的專業人士或信任的人；若有即時危險，請聯絡所在地的緊急支援。",
  "Your answers could fit more than one direction, so I don't want to assume what is right for you. You can review the options and choose what feels most useful.":
    "你的回答可能符合多種方向，因此不宜預設哪一種最適合你。你可以查看各項選擇，再決定目前最有幫助的方式。",
  "Based on what you've shared, this combination may offer a helpful starting point for your current concerns and support preferences.":
    "根據你的分享，這些取向可作為目前需求與支援偏好的初步參考。",
  "Routing result": "建議方向",
  "The routing service returned no result.": "分析服務未能提供建議。",
  "Survey routing failed. Please try again.": "問卷分析失敗，請再試一次。",
  "A quick check before the survey": "問卷開始前的小確認",
  "Please get support first": "請先尋求協助",
  "Response guidance": "回答指引",
  "Please answer based on concerns from the past two weeks, or the one concern you most want to address right now.":
    "請根據過去兩週的困擾，或目前最想處理的一件事作答。",
  "Safety question": "安全相關問題",
  "Select your safety check answer": "選擇安全確認的回答",
  "Right now, do you have thoughts, plans, or preparations to harm yourself or someone else; are you worried you may lose control or cannot keep yourself safe; are you facing violence, threats, or another immediate danger; or are you unable to manage basic self-care?":
    "此刻你是否有傷害自己或他人的想法、計劃或準備；擔心自己可能失控或無法確保自身安全；正面對暴力、威脅或其他即時危險；或無法處理基本自理需要？",
  Yes: "是",
  No: "否",
  "Please pause the regular survey and its results. Contact a qualified professional, someone you trust, or emergency support where you are. If you are in immediate danger, seek in-person help as soon as possible and try not to be alone.":
    "請暫停一般問卷及查看結果。請聯絡合資格的專業人士、你信任的人，或所在地的緊急支援。如你正面臨即時危險，請盡快尋求當面協助，並盡量不要獨處。",
  "Change my answer": "更改我的回答",
  "Counselling approaches": "輔導取向",
  "My initial choice": "我的初步選擇",
  "Select your preferred counselling approach": "選擇你偏好的輔導取向",
  "Not sure yet": "暫時不確定",
  "Your selection is a starting preference, not a diagnosis or commitment.":
    "你的選擇只反映目前的偏好，並非診斷或承諾。",
  "Continue to survey": "繼續填寫問卷",
  "Please read the brief introductions below, then select the approach you would most like to explore first.":
    "請先閱讀以下簡介，再選擇你最想了解的輔導取向。",
  "Please complete the safety check to continue.": "請完成安全確認後繼續。",
  "May suit:": "可能適合：",
  "Not sure": "不確定",
  "When emotions are intense, my body becomes noticeably tense, I feel out of control, or I act impulsively.":
    "情緒強烈時，我的身體會明顯緊繃、感到失控，或出現衝動行為。",
  "What is the one thing you most want to change?": "你最希望改變的一件事是什麼？",
  "A · CBT: Cognitive Behavioral Therapy": "A · CBT：認知行為治療",
  "Focuses on the cycle between thoughts, emotions, and behaviors. Sessions are often structured around a specific event: noticing automatic thoughts, checking the evidence, and trying a more balanced, practical response.":
    "聚焦想法、情緒與行為之間的循環。會談通常圍繞特定事件進行：留意自動想法、檢視證據，並嘗試較平衡且實際的回應。",
  "Catastrophizing, self-blame, repeated worry, perfectionism, or an interest in practical thinking tools.":
    "可能適合：災難化思考、自責、反覆擔憂、完美主義，或希望學習實用思考工具。",
  "B · BA / MI: Action and Motivation": "B · BA / MI：行動與動機",
  "Behavioral Activation uses small, specific activities to rebuild action, routine, and positive feedback. Motivational Interviewing uses collaborative conversation to explore mixed feelings about change and support your own choices.":
    "行為活化透過小而具體的活動，逐步重建行動、日常規律與正向回饋。動機式晤談透過合作對話探索你對改變的矛盾感受，並支持你作出自己的選擇。",
  "Procrastination, avoidance, low motivation, difficulty getting started, or mixed feelings about change.":
    "可能適合：拖延、逃避、動機低落、難以開始，或對改變抱有矛盾感受。",
  "C · DBT Skills: Emotion Regulation": "C · DBT 技巧：情緒調節",
  "Builds skills in distress tolerance, emotion regulation, mindfulness, and interpersonal effectiveness. When arousal is high, the first step is to steady the body and behavior before analyzing the problem.":
    "培養承受困擾、調節情緒、正念及人際效能等技巧。情緒激動時，先穩定身體與行為，再分析問題。",
  "Intense emotions, impulsive reactions, high physical arousal, or a need for practical skills during difficult moments.":
    "可能適合：情緒強烈、反應衝動、身體高度緊繃，或希望在困難時刻學習實用技巧。",
  "D · IPT / SFBT: Relationships": "D · IPT / SFBT：人際關係",
  "Interpersonal Psychotherapy focuses on important relationships, role changes, grief, and social support. Solution-Focused Brief Therapy focuses on the change you want, times when the problem is less present, and a small next step.":
    "人際心理治療聚焦重要關係、角色轉變、哀傷及社會支援。焦點解決短期治療聚焦你希望的改變、問題較少出現的時刻，以及一個小小的下一步。",
  "Conflict, loneliness, communication difficulties, unclear boundaries, or changes in relationship roles.":
    "可能適合：衝突、孤單、溝通困難、界線不清，或關係角色有所轉變。",
  "E · ACT / PPI: Values and Growth": "E · ACT / PPI：價值與成長",
  "Acceptance and Commitment Therapy supports making room for difficult experiences, clarifying values, and taking committed action. Positive Psychology interventions focus on strengths, resources, meaning, and positive activities.":
    "接納與承諾治療協助接納困難經歷、釐清價值觀並採取持續行動。正向心理介入則聚焦優勢、資源、意義及正向活動。",
  "Feeling lost about values or long-term direction, self-exploration, or building a more meaningful life.":
    "可能適合：對價值觀或長遠方向感到迷惘、自我探索，或希望建立更有意義的生活。",
  "I often fall into worst-case predictions, self-blame, or repeated self-doubt.":
    "我經常陷入最壞情況的預想、自責或反覆自我懷疑。",
  "I want to learn to check the evidence for my thoughts and form a more balanced view.":
    "我想學習檢視想法的證據，形成較平衡的觀點。",
  "I know what to do, but procrastination, avoidance, or low motivation makes it hard to start.":
    "我知道該做什麼，但拖延、逃避或缺乏動力令我難以開始。",
  "I need help breaking problems into smaller steps and restoring my momentum and daily rhythm.":
    "我需要協助把問題拆成較小步驟，並重拾行動力與日常節奏。",
  "What I need most right now is concrete skills to stabilize my emotions and physical reactions.":
    "我目前最需要的是能穩定情緒與身體反應的具體技巧。",
  "My main difficulties are related to conflict, loneliness, role changes, or boundaries.":
    "我主要的困難與衝突、孤單、角色轉變或界線有關。",
  "I want to improve communication, expressing my needs, or my relationship patterns.":
    "我想改善溝通、表達需求或人際互動模式。",
  "I feel confused about my life direction, values, or what I truly want.":
    "我對人生方向、價值觀或自己真正想要的事感到迷惘。",
  "I want to understand recurring patterns and make choices that better fit my long-term values.":
    "我想了解反覆出現的模式，並作出更符合長遠價值觀的選擇。",
  "I want the counselor to provide structure, goals, and exercises.":
    "我希望輔導員提供清晰的方向、目標及練習。",
  "I want to set the pace and direction of the discussion myself.":
    "我希望自行決定討論的步調與方向。",
  "I want to focus more on the present and the future.": "我希望多關注現在與未來。",
  "I also want to explore past experiences and how they shaped me.":
    "我也希望探索過去經歷及其對我的影響。",
  "I want gentle support first.": "我希望先得到溫和的支援。",
  "I want my views to be challenged in a measured way.": "我希望有人以適當方式挑戰我的觀點。",
  "I prefer practical skills and action steps.": "我偏好實用技巧與行動步驟。",
  "I prefer deeper emotional experience and self-exploration.": "我偏好深入體驗情緒與自我探索。",
  "Voice recording is not supported in this browser. Try a recent version of Chrome, Edge, or Firefox.":
    "此瀏覽器不支援語音錄製。請嘗試使用較新版本的 Chrome、Edge 或 Firefox。",
  "Video recording is not supported in this browser. Try a recent version of Chrome, Edge, or Firefox.":
    "此瀏覽器不支援短片錄製。請嘗試使用較新版本的 Chrome、Edge 或 Firefox。",
  "Camera preview": "鏡頭畫面預覽",
  "Put your thoughts into words.": "以文字整理你的想法。",
  "Voice reflection": "語音反思",
  "Generating your report": "正在產生報告",
  "Your reflection is being analyzed. This may take a moment.": "正在分析你的反思，可能需要一些時間。",
  "Start your assessment.": "開始自我評估。",
  "Choose how you want to reflect today.": "請選擇反思形式。",
  "Record video": "錄製短片",
  "Record a short video and voice reflection.": "以短片記錄你的反思。",
  "Available now": "現正提供",
  "Record voice": "語音反思",
  "Use your voice, with no camera.": "以語音記錄反思，無須啟用鏡頭。",
  "Write text": "文字反思",
  "Type your reflection.": "以文字記錄反思內容。",
  "Video reflection": "短片反思",
  "Record a moment in your own words.": "用自己的話記錄這段經歷。",
  "Camera and microphone stay on this page. Recordings are sent to the assessment service when you submit.":
    "鏡頭和咪高峰只會在此頁面啟用。提交後，錄製內容會傳送至評估服務。",
  Camera: "鏡頭",
  Microphone: "咪高峰",
  "Recording ready": "錄製完成",
  "Voice recording": "語音錄製",
  "Text reflection": "文字反思",
  "Submit assessment": "提交自我評估",
  "Submitting...": "正在提交...",
  "A quiet view of what keeps returning.": "安靜地回望那些反覆出現的事物。",
  "Return to Companion": "返回陪伴對話",
  "How are you feeling?": "你現在感覺如何？",
  "Please select an emotion": "請選擇一種情緒。",
  "Failed to save emotion": "無法儲存情緒記錄。",
  "Failed to delete entry": "無法刪除記錄。",
  "No entries yet. Start logging your emotions!": "暫時未有記錄。開始記下你的情緒吧！",
  "Happy": "開心",
  "Content": "滿足",
  "Neutral": "平靜",
  "Sad": "難過",
  "Anxious": "焦慮",
  "Angry": "生氣",
  "Tired": "疲倦",
  "Excited": "興奮",
  "Grateful": "感恩",
  "Lonely": "孤單",
  "Stressed": "有壓力",
  "Hopeful": "充滿希望",
  "Work": "工作",
  "Relationships": "人際關係",
  "Family": "家庭",
  "Study": "學業",
  "Health": "健康",
  "Sleep": "睡眠",
  "Social": "社交",
  "Exercise": "運動",
  "Self-care": "自我照顧",
  "Finances": "財務",
  "Intensity": "強度",
  "Mild": "輕微",
  "Moderate": "中等",
  "Intense": "強烈",
  "Notes (Optional)": "備註（可選）",
  "What triggered this feeling? Any context you want to remember...":
    "甚麼引發了這種感受？有甚麼背景資料想記下來？",
  "Save Emotion Entry": "儲存情緒記錄",
  "Saving...": "正在儲存...",
  "Loading entries...": "正在載入記錄…",
  "Emotion Tracking": "情緒追蹤",
  "Log your daily emotions and discover patterns in your wellbeing journey":
    "記下每日情緒，了解情緒隨時間的變化。",
  "Log Emotion": "記錄情緒",
  "History": "記錄",
  "Insights": "洞察",
  "Intensity (1-10)": "情緒強度（1–10）",
  "Notes": "備註",
  "Save": "儲存",
  "Loading local backend...": "正在載入本地後端…",
  "Local backend pattern memory": "本地後端的模式記憶",
  "Demo fallback: backend unavailable": "示範資料（後端暫時無法使用）",
  "Local backend assessment report": "本地後端評估報告",
  "Conversation report": "對話報告",
  "Demo fallback: no backend session yet": "示範資料（尚未建立後端對話）",
  Source: "來源",
  Timestamp: "時間",
  Paused: "已暫停",
  Clear: "無風險",
  Fallback: "後備內容",
  "Strengths you described": "你提到的個人優勢",
  "Possible next steps": "可能的下一步",
  "Questions to carry forward": "值得繼續思考的問題",
  "Not available": "無法取得",
  "What surfaced": "浮現的想法",
  "What to explore next": "接下來可以探索",
  "Close detail": "關閉詳細資訊",
  Feeling: "感受",
  "Coping path": "應對方式",
  Pattern: "模式",
  Thinking: "想法",
  "Observed cues": "觀察到的線索",
  "Reflection question": "反思問題",
  "Continue with a deeper reflection.": "繼續深入反思。",
  "Continue with a light check-in.": "繼續進行簡短近況檢視。",
  "Your mirror becomes clearer over time.": "隨著時間，你會更了解自己。",
  "Reflection timeline": "反思進程",
  "Pattern tracker": "模式追蹤",
  "Most repeated theme": "最常出現的主題",
  "Repeated response": "重複出現的反應",
  "Possible shift": "可能的轉變",
  Today: "今天",
  Response: "反應",
  Coping: "應對",
  "new observation": "新的觀察",
  "more self-observation": "更多自我觀察",
  "still forming": "仍在形成",
  "Event clarity": "事件清晰度",
  "Feeling named": "辨認感受",
  "Pattern noticed": "留意模式",
  "Alternative view": "其他觀點",
  "Next step": "下一步",
  "Just now": "剛剛",
  "Select Date": "選擇日期",
  "Tags (Optional)": "標籤（可選）",
  "Total Entries": "記錄總數",
  "Save Emotion": "儲存情緒",
  Calm: "平靜",
  "Daily life": "日常生活",
  "Trial account administration": "試用帳戶管理",
  "CSV must be no larger than 128 KiB.": "CSV 檔案不得大於 128 KiB。",
  "Preview CSV": "預覽 CSV",
  "Account operation result": "帳戶操作結果",
  "Account settings / sign out": "帳戶設定／登出",
  "Checking administrator access...": "正在確認管理員權限...",
  "Administrator access and a completed password change are required.":
    "需要管理員權限並完成密碼變更。",
  "Refresh history": "重新整理記錄",
  "Download result CSV": "下載結果 CSV",
  "Reset participant password": "重設參與者密碼",
  "Log out and return to sign in": "登出並返回登入頁",
  "Continue from your latest reflection": "從最近一次反思繼續",
  Companion: "陪伴對話",
  Light: "簡短檢視",
  "Counselling sample": "輔導服務範例",
  "Coffee sample": "咖啡地點範例",
  "Search campus events": "搜尋校園活動",
  Step: "第",
  of: "步，共",
  "Move through each prompt at your own pace. Your answers shape the reflection report.":
    "按自己的步伐回答各項問題，你的答案會用來整理成反思報告。",
  "Load sample": "載入範例",
  Next: "下一步",
  Text: "文字",
  Voice: "語音",
  Send: "傳送",
  "Connecting to conversation backend...": "正在連接對話服務…",
  "Conversation backend unavailable": "對話服務目前無法使用",
  "Message could not be sent. Please try again.": "無法傳送訊息，請再試一次。",
  "Sample conversation complete.": "範例對話已完成。",
  "Sample could not be loaded. Please try again.": "無法載入範例，請再試一次。",
  "Report could not be generated. Please try again.": "無法產生報告，請再試一次。",
  "Voice reflection captured. In this demo, I will add a short text note to continue.":
    "已記錄語音反思。此示範會加入一段簡短文字備註以繼續。",
  "Your conversation is being analyzed. This may take a moment.": "正在分析你的對話，可能需要一些時間。",
  "Conversation messages": "對話訊息",
  Sources: "資料來源",
  " · Retrieved ": " · 擷取時間：",
  " · Verified ": " · 驗證時間：",
  "Sample complete": "範例已完成",
  "Loading sample...": "正在載入範例…",
  "Finish conversation and generate report": "結束對話並產生報告",
  "Generating report...": "正在產生報告…",
  "Conversation finished. Your reflection report is ready.": "對話已結束，反思報告已準備就緒。",
  "What feels familiar here?": "這裡有哪些部分讓你感到熟悉？",
  "Write a few words...": "寫下幾句話…",
  "Local placeholder. No speech-to-text or voice analysis.":
    "此裝置上的示範功能尚未提供語音轉文字或語音分析。",
  Stop: "停止",
  Record: "錄製",
  "Recording locally...": "正在此裝置錄音…",
  "Voice reflection captured.": "語音反思已記錄。",
  "Continue with voice note": "使用語音備註繼續",
  "Local reflection only. Not diagnosis or therapy.": "內容只供個人反思，並非診斷或治療。",
  "Session reflection": "本次反思",
  "Conversation Reflection Report": "對話反思報告",
  "A summary of this conversation and how it connects with your previous reflections.":
    "本次對話摘要，以及它與過往反思之間的關聯。",
  "Close report": "關閉報告",
  Conversation: "對話",
  Generated: "產生時間",
  Mode: "模式",
  "Main topic": "主要主題",
  "Local report details": "示範報告說明",
  "Source: local FastAPI backend. Logic: rule-based pattern summary using saved demo sessions only.":
    "來源：本地 FastAPI 後端。分析方式：只根據已儲存的示範對話，以規則整理模式摘要。",
  "Executive summary": "重點摘要",
  "Today's reflection in one sentence": "用一句話總結今天的反思",
  "Longitudinal comparison": "歷程比較",
  "Compared with earlier reflections": "與先前反思相比",
  "Cautious local summary using saved demo reflections.": "根據已儲存的示範反思整理而成的審慎摘要。",
  "Session 1 to today": "從第 1 次至今",
  "Reflection markers": "反思指標",
  "Pattern tracking": "模式追蹤",
  "These are reflection markers, not clinical scores.": "這些是反思指標，並非臨床評分。",
  "Current conversation map": "本次對話脈絡",
  "Topic to new opening": "從主題找到新方向",
  to: "接著",
  "Change signal": "改變跡象",
  "What changed from previous sessions?": "與先前對話相比，有何變化？",
  "Earlier pattern": "過往模式",
  "Today's possible movement": "今天可能出現的變化",
  "Next reflection": "下一次反思",
  Question: "問題",
  "Suggested prompt": "建議提示",
  "This is a reflection summary, not diagnosis or therapy.":
    "這是反思摘要，並非診斷或治療。",
  "Continue this topic": "繼續這個主題",
  "View Memory": "查看記憶",
  "Repeated thread": "反覆出現的線索",
  "What is new today": "今天的新發現",
  "Today's conversation continued a local self-awareness reflection.":
    "今天的對話延續了本地自我認識反思。",
  "A possible repeated thread is still forming across saved reflections.":
    "反覆出現的線索仍在已儲存的反思中逐漸形成。",
  "This conversation added one more point of self-observation.":
    "這次對話多了一個自我觀察的角度。",
  "The user may be noticing the pattern before reacting automatically.":
    "你或許開始在自動反應前留意到這個模式。",
  "Deeper reflection": "深入反思",
  "Companion reflection": "陪伴對話反思",
  "What did you notice faster this time than before?": "這次你比以前更快注意到什麼？",
  "Help me separate what happened from what I assumed.":
    "請幫助我分辨實際發生的事與我的假設。",
  "pressure around performance": "對表現的壓力",
  "linking progress with self-expectation": "將進展與自我期望連結",
  "pushing through or delaying when overwhelmed": "感到不堪負荷時勉強撐下去或延後處理",
  "noticed one possible interpretation": "留意到一種可能的解讀",
  "kept the next step concrete": "讓下一步保持具體",
  "left room for an alternative view": "為其他觀點保留空間",
  "Session 1": "第 1 次",
  "Session 2": "第 2 次",
  "Session 3": "第 3 次",
  earlier: "過往",
  "current topic": "目前主題",
  "Future reflection": "未來反思",
  "future reflection": "未來反思",
  past: "過往",
  now: "現在",
  next: "下一步",
  complete: "已完成",
  future: "未來",
  "The topic is concrete enough to revisit.": "主題已足夠具體，可再次回顧。",
  "Feeling language can be added later.": "之後可以再補充感受的描述。",
  "A possible thread is visible.": "已看見一條可能的線索。",
  "Another interpretation can be explored.": "可以探索另一種解讀。",
  "The next action stays small.": "下一個行動保持簡單。",
  "Trigger / Topic": "觸發因素／主題",
  Interpretation: "解讀",
  "A possible pattern is still forming": "可能的模式仍在形成",
  "Response tendency": "反應傾向",
  "Pause before the next response": "下次回應前先停一停",
  "New opening": "新的方向",
  "Choose one concrete next step": "選擇一個具體的下一步",
  "Phase ": "階段 ",
  "Thinking...": "思考中…",
  "Loading sample ": "正在載入範例 ",
  " of ": "／",
  "Sample ": "範例 ",
  " loaded.": " 已載入。",
  "Load sample ": "載入範例 ",
  "What happened recently?": "最近發生了什麼事？",
  "Start with one moment. No need to explain everything.": "從一個片段開始，不必解釋所有事情。",
  "A group conversation stayed with me after the meeting ended.": "會議結束後，我仍一直想著小組中的一段對話。",
  "What did you feel in that moment?": "那一刻你有什麼感受？",
  "Use ordinary words. This is a mirror, not a test.": "用平常的語言描述即可。這是一面鏡子，不是一場測驗。",
  "Tense, disappointed, responsible, or unsure.": "緊張、失望、覺得有責任，或不確定。",
  "What did you tell yourself it meant?": "你告訴自己這代表什麼？",
  "Notice the meaning that formed quickly.": "留意當下很快浮現的想法。",
  "I told myself I was carrying more than everyone else.": "我告訴自己，我承擔的事情比其他人都多。",
  "How did you respond?": "你當時如何回應？",
  "Look at the next movement: speaking, pausing, replaying, avoiding, planning.":
    "看看接下來的反應：說出來、停一停、反覆回想、避開，或作出計劃。",
  "I became quiet and kept replaying what I should have said.":
    "我沉默下來，不斷回想自己本來應該說些什麼。",
  "What would you like to understand about yourself?": "你想更了解自己哪一方面？",
  "This question becomes the first thread of the conversation.": "這個問題會成為對話的第一條線索。",
  "Why responsibility feels so personal to me.": "為什麼責任感對我而言如此切身？",
  "Optional free reflection": "自由反思（可選）",
  "Add anything that did not fit the structured fields.": "補充任何未能填入上述欄位的內容。",
  "One extra detail, uncertainty, or question you want the mirror to hold.":
    "補充一項你希望心靈之鏡記住的細節、疑問或不確定之處。",
  Assessment: "評估",
  Reflection: "反思",
};

type TranslationCache = {
  original: string;
  translated: string;
};

const originalTextNodes = new WeakMap<Node, TranslationCache>();
const originalAttributes = new WeakMap<Element, Map<string, TranslationCache>>();

function translateText(value: string, locale: Locale): string {
  const trimmed = value.trim();
  if (!trimmed) return value;
  const leading = value.slice(0, value.indexOf(trimmed));
  const trailing = value.slice(value.indexOf(trimmed) + trimmed.length);
  let translated = trimmed;
  if (locale === "zh-TW") {
    const statementRating = /^Statement (\d+) rating$/.exec(trimmed);
    const loadingSample = /^Loading sample (\d+) of (\d+)\.\.\.$/.exec(trimmed);
    if (statementRating) {
      translated = `第 ${statementRating[1]} 題評分`;
    } else if (loadingSample) {
      translated = `正在載入範例 ${loadingSample[1]}/${loadingSample[2]}…`;
    } else {
      const loadSample = /^Load sample (\d+)\/(\d+)$/.exec(trimmed);
      const loadedSample = /^Sample (\d+) loaded\.$/.exec(trimmed);
      const phase = /^Phase (\d+)(?: · Q(\d+))?$/.exec(trimmed);
      const session = /^Session (\d+)$/.exec(trimmed);
      const step = /^Step (\d+) of (\d+)$/.exec(trimmed);
      if (loadSample) translated = `載入範例 ${loadSample[1]}/${loadSample[2]}`;
      else if (loadedSample) translated = `範例 ${loadedSample[1]} 已載入。`;
      else if (phase) translated = `階段 ${phase[1]}${phase[2] ? ` · 問題 ${phase[2]}` : ""}`;
      else if (session) translated = `第 ${session[1]} 次`;
      else if (step) translated = `第 ${step[1]} 步，共 ${step[2]} 步`;
      else translated = translations[trimmed] ?? trimmed;
    }
  }
  return `${leading}${translated}${trailing}`;
}

type LocaleContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
};

const LocaleContext = createContext<LocaleContextValue | null>(null);

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    const saved = window.localStorage.getItem(localeStorageKey);
    if (saved === "zh-TW" || saved === "en") setLocaleState(saved);
  }, []);

  const setLocale = useCallback((nextLocale: Locale) => {
    window.localStorage.setItem(localeStorageKey, nextLocale);
    setLocaleState(nextLocale);
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale === "zh-TW" ? "zh-Hant" : "en";
    const localizedTitle = translateText("TDG Wellbeing Mirror", locale);
    document.title = localizedTitle;
    const titleObserver = new MutationObserver(() => {
      if (document.title !== localizedTitle) document.title = localizedTitle;
    });
    titleObserver.observe(document.head, { childList: true, characterData: true, subtree: true });
    const translateNode = (node: Node) => {
      if (node.nodeType === Node.TEXT_NODE && node.nodeValue) {
        const current = node.nodeValue;
        let cached = originalTextNodes.get(node);
        if (!cached || (current !== cached.original && current !== cached.translated)) {
          cached = { original: current, translated: current };
          originalTextNodes.set(node, cached);
        }
        const translated = translateText(cached.original, locale);
        cached.translated = translated;
        if (translated !== current) node.nodeValue = translated;
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        const element = node as Element;
        if (["CODE", "PRE", "SCRIPT", "STYLE"].includes(element.tagName)) return;
        let attributeCache = originalAttributes.get(element);
        if (!attributeCache) {
          attributeCache = new Map();
          originalAttributes.set(element, attributeCache);
        }
        for (const attribute of ["aria-label", "alt", "placeholder", "title"]) {
          const value = element.getAttribute(attribute);
          if (value) {
            let cached = attributeCache.get(attribute);
            if (!cached || (value !== cached.original && value !== cached.translated)) {
              cached = { original: value, translated: value };
              attributeCache.set(attribute, cached);
            }
            const translated = translateText(cached.original, locale);
            cached.translated = translated;
            if (translated !== value) element.setAttribute(attribute, translated);
          }
        }
        if (element.tagName !== "TEXTAREA") {
          for (const child of Array.from(element.childNodes)) translateNode(child);
        }
      }
    };
    translateNode(document.body);

    const observer = new MutationObserver((records) => {
      for (const record of records) {
        if (record.type === "characterData") translateNode(record.target);
        else if (record.type === "attributes") translateNode(record.target);
        else for (const node of Array.from(record.addedNodes)) translateNode(node);
      }
    });
    observer.observe(document.body, {
      attributes: true,
      attributeFilter: ["aria-label", "alt", "placeholder", "title"],
      characterData: true,
      childList: true,
      subtree: true
    });
    return () => {
      observer.disconnect();
      titleObserver.disconnect();
    };
  }, [locale]);

  const value = useMemo(() => ({ locale, setLocale }), [locale, setLocale]);
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useLocale(): LocaleContextValue {
  const context = useContext(LocaleContext);
  if (!context) throw new Error("useLocale must be used within LocaleProvider");
  return context;
}
