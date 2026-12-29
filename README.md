# Koryxcli Official Website (Auto-Sync Pro Max)

موقع قناة **Koryxcli (كوريكس سي ال اي)** الرسمي — مستضاف مجانًا على **GitHub Pages** ويتحدّث **تلقائيًا كل ساعة** عبر **GitHub Actions**.

## المميزات الذكية
- **ربط تلقائي ذكي بدون روابط في الوصف:** يكفي إنك تكتب اسم الأداة في عنوان الفيديو (أو ترفع المستودع في نفس الفترة)، والسكريبت هيربط الفيديو بمستودع GitHub وزر التحميل أوتوماتيك.
- **عدّاد المشتركين والمشاهدات المباشر:** عبر YouTube Data API v3 (مجاني تمامًا، المفتاح محفوظ بأمان في GitHub Secrets).
- **عدّاد البرامج والفيديوهات:** يتحدّث تلقائيًا أول ما تنزل فيديو أو أداة جديدة.

## خطوات التشغيل
1. ارفع الملفات في مستودع عام (**Public**) على `Kroyxcli` باسم `kroyxcli.github.io` (أو أي اسم آخر).
2. **Settings ← Pages:** اختر `Deploy from a branch` ← الفرع `main` والمجلد `/ (root)` ← **Save**.
3. **Settings ← Actions ← General ← Workflow permissions:** اختر **Read and write permissions** ← **Save**.
4. **(اختياري لعرض المشتركين والمشاهدات):**
   - احصل على مفتاح **YouTube Data API v3** مجاني من Google Cloud Console.
   - ادخل **Settings ← Secrets and variables ← Actions ← New repository secret**.
   - الاسم: `YOUTUBE_API_KEY` والقيمة: المفتاح ← **Add secret**.
5. **Actions ← Auto Sync YouTube & GitHub ← Run workflow** للتشغيل الفوري.

## تعديل التصميم
ملف `style.css` مبني مسبقًا. لو أضفت كلاسات Tailwind جديدة، أعد بناءه:
```
npx tailwindcss@3.4.17 -c tailwind.config.js -i input.css -o style.css --minify
```
