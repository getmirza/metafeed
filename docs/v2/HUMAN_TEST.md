# Metafeed v2 human test (phase 1)

Test address: `https://getmirza.ir/feed/`. The old address `https://feed.getmirza.ir` redirects
there. Sign-in is the Mirza account on `getmirza.ir`.

Parts marked **JUDGE** need your opinion. All other steps have one correct result. Write
"pass" or "fail" for each step. For a failure, send the step number, a screenshot, and the story
title (see "Report a problem").

## Prerequisites

1. Use a Mirza test account that has signed in to `getmirza.ir` before.
2. Use Chrome or Safari with developer tools, or two windows of one browser.
3. Prepare two widths. **Phone** is 390 px wide (use the device toolbar, iPhone 12/13/14, or a
   real phone). **Desktop** is 1280 px wide (any window wider than 1100 px).
4. Ask the owner to confirm that the new version is deployed and that the account has at least
   one project with a built feed for today. The owner runs the commands in the pull request.
   If the account has no project, do part 10 first, then return to part 1.
5. Make sure you can reach two assistant actions that call the language model. Each one uses one
   of your 30 daily assistant calls.

## Start point

1. Open `https://getmirza.ir/feed/` in a new tab.

   Expected result: The page shows `متافید` with the label `آزمایشی`. If you are signed out, it
   shows `ورود با حساب میرزا`.

2. Select `ورود با حساب میرزا` if it is shown. Sign in.

   Expected result: You return to the feed. The sign-in prompt is gone.

3. Open `https://feed.getmirza.ir`.

   Expected result: The browser goes to `https://getmirza.ir/feed/`.

Repeat parts 1 to 12 at **Phone** (390 px) and at **Desktop** (1280 px). Differences between the
two widths are written in each part.

## Part 1. Combined feed (`همه`)

1. Open `https://getmirza.ir/feed/`.

   Expected result: The title is `همه`. A list of story rows appears. Phone: a bar at the bottom
   shows `خانه` and `من`. Desktop: a sidebar shows `همه`, `نگه‌داشته‌ها`, `پروژه‌ها` with your
   projects and `پروژهٔ تازه`.

2. Look at one row.

   Expected result: The row shows the source name, a title, and a short text. It can also show a
   picture. A row from outside your sources shows the label `از بیرون منبع‌های تو`. A row about a
   video shows a video mark. A row that other sources also reported shows
   `+N منبع همین را گفته‌اند`.

3. Scroll to the end of the list.

   Expected result: The last line is `برگزیدهٔ امروز تمام شد`.

4. **JUDGE.** Look at the whole list. Is it clear what each row is about, and does the look
   feel like a normal feed that you know?

   Expected result: You can read every row quickly. Pictures are not stretched or cut badly.
   Persian text reads right to left without broken words.

5. Desktop only. Look at the layout.

   Expected result: Three columns: sidebar, list, and the open post on the left. The first row is
   selected and its post is shown.

6. Phone only. Look at the layout.

   Expected result: One column. No horizontal scroll bar appears on the page.

## Part 2. Project feed and day chips

1. Select one project: phone, in the tab bar under the top bar (tab names are `همه` and your
   project names). Desktop, in the sidebar under `پروژه‌ها`.

   Expected result: The title is the project name. The line under it shows `امروز` and the
   number of stories (for example `۱۲ مطلب`).

2. Look at the row of day chips (the group named `روز`).

   Expected result: The chip for today is selected. Other days that have a feed are listed.

3. Select an earlier day chip.

   Expected result: The list changes to the stories of that day. The selected chip changes.

4. Select the chip for today again.

   Expected result: Today's list returns.

5. Select `منابع` near the title (right of the title; the button also has the name `منابع و تنظیمات`).

   Expected result: The project page opens (see part 10). Select the back link `پروژه` to return.

6. If a project has no stories today, open it.

   Expected result: The page shows `امروز چیز تازه‌ای برای این موضوع پیدا نشد.` and a button
   `رفتن به منابع`. If no project is empty, write "not testable".

## Part 3. Items of one source

1. Open a project feed. Find the row of circles named `منابع` above the list (one circle per
   source).

   Expected result: Each circle shows one source. If the project has no feed source, the row is
   not shown. Then write "not testable" and use another project.

2. Select one circle.

   Expected result: A list named `مطلب‌های منبع` opens under the circles with the newest stories
   of that source. Stories that were picked have a small `برگزیده` mark.

3. Select the same circle again.

   Expected result: The list closes.

4. Select a circle of a source that has no saved stories, if there is one.

   Expected result: The text `مطلبی از این منبع ذخیره نشده است.` appears. If there is no such
   source, write "not testable".

## Part 4. Like

1. Find a row that is not liked. Select the heart button `پسند`.

   Expected result: The heart fills at once and stays filled.

2. Reload the page (`F5`).

   Expected result: The same row still has a filled heart.

3. Select the heart again.

   Expected result: The heart empties.

4. Select the heart once more and reload.

   Expected result: The row is liked again after the reload.

5. Check that no number of likes is shown anywhere.

   Expected result: No count of likes appears on any row or page. A like is private.

6. Desktop only. Click an empty part of the page. Press `L` (the page must not have a text
   field in focus).

   Expected result: The like of the selected row switches on or off.

## Part 5. Keep (`نگه دار`)

1. Select `نگه دار` on a row that is not kept.

   Expected result: The button changes to its kept state. The row stays in the list.

2. Reload the page.

   Expected result: The row is still kept.

3. Open `من` (phone: bottom bar; desktop: sidebar `نگه‌داشته‌ها`).

   Expected result: The kept story is in the saved list (see part 11).

4. Desktop only. Select another row. Press `S`.

   Expected result: That row is kept.

## Part 6. Reject (`نخواستم`) and the read mark

1. Select the three dots `گزینه‌ها` on a row.

   Expected result: A menu opens with `نخواستم`.

2. Select `نخواستم`.

   Expected result: The row becomes paler. `نخواستم` is disabled for it. The row stays in
   today's list.

3. Reload the page.

   Expected result: The row is still rejected.

4. Look at the list (both widths) and at the sidebar (desktop only).

   Expected result: Titles of stories that you have opened or reacted to are in a lighter
   weight than the new titles. Desktop: a project with unread stories shows a number in the
   sidebar. Phone: the tabs show no number.

5. Open one story that has a bold title (part 7), then return to the list.

   Expected result: The title of that story is now in the lighter weight. Desktop: the unread number of
   the project is lower by one after a reload.

## Part 7. Post page

1. Phone: select a row. Desktop: the post is already shown on the left, select another row.

   Expected result: The post shows the title, the picture if there is one, and the summary. Phone:
   the address changes to `/feed/p/<project>/s/<story>` and a `بازگشت` link is shown.

2. Check the button to the source.

   Expected result: The button reads `خواندن متن کامل در <source name>`. It opens the source
   article in a new tab. The post page does not show the full article.

3. If the story was reported by more than one source, look below the buttons.

   Expected result: A title `همین خبر در N منبع دیگر تو` and a list of links. If no such story
   exists, write "not testable".

4. Select `پسند` and `نگه دار` on the post page.

   Expected result: Both buttons work as in parts 4 and 5.

5. Desktop only. Look at the line that shows the place in the list.

   Expected result: The text is `N از M برگزیدهٔ امروز`. Press `J`: the next story opens. Press `K`:
   the previous story opens.

6. Phone only. Select `بازگشت`.

   Expected result: You return to the list at the same place.

7. **JUDGE.** Look at the post. Is the summary correct and in good Persian? Is the picture
   about the story and sharp enough?

   Expected result: The summary matches the title. The picture is related to the story or is
   removed. A picture that fails to load leaves no empty frame.

## Part 8. Assistant

Every action below that calls the language model uses one of the 30 daily calls. `خلاصه کن` and `جزوه‌اش کن`
on the same story a second time cost nothing (the answer is stored). A question and a rewrite
always cost one call.

1. Open one story that is not kept. Select the round gradient button `دستیار`.

   Expected result: Phone: a bottom sheet opens. Desktop: a popover opens from the button. The
   title is `دستیار متافید` with `برای همین مطلب`. Five items are listed: `سؤال بپرس`,
   `خلاصه کن`, `جزوه‌اش کن`, `چرا این مطلب مهم است؟`, `بازآفرینی برای انتشار`.

2. Look at `بازآفرینی برای انتشار`.

   Expected result: It is disabled. Its hint is `اول نگه دار`.

3. Select `چرا این مطلب مهم است؟`.

   Expected result: A result titled `چرا مهم است` appears at once. It is one Persian sentence.
   This action does not use a call.

4. Select `دستیار`, then `خلاصه کن`.

   Expected result: `در حال نوشتن…` shows, then a result titled `خلاصه در سه خط` with about three
   lines of Persian.

5. Select `دستیار`, then `جزوه‌اش کن`.

   Expected result: A result titled `جزوه` with short notes.

6. Select `دستیار`, then `سؤال بپرس`.

   Expected result: A field `پرسش شما` with the help text `بین ۵ تا ۳۰۰ نویسه` and a button
   `فرستادن پرسش`.

7. Enter a question of fewer than 5 characters.

   Expected result: The button `فرستادن پرسش` stays disabled.

8. Enter a real question about the story. Select `فرستادن پرسش`.

   Expected result: A Persian answer appears with links to sources.

9. Select `نگه دار` on the story. Select `دستیار`, then `بازآفرینی برای انتشار`.

   Expected result: The fields `قالب` (`کوتاه`, `رشته`, `یادداشت`), `برداشت من` (help text
   `اختیاری، حداکثر ۳۰۰ نویسه`) and the button `ساختن` appear.

10. Select a format. Select `ساختن`.

    Expected result: Rewritten text appears with the button `کپی`.

11. Select `کپی`.

    Expected result: The button shows `کپی شد`. Paste in a text field: the pasted text is the
    rewritten text.

12. Select `دستیار`, then `خلاصه کن` again on the same story.

    Expected result: The same summary appears at once, without a wait.

13. Check the quick buttons (chips) under the post, named `کارهای سریع دستیار`.

    Expected result: The chips run the same actions as the menu.

14. **JUDGE.** Read the summary, notes, answer and rewrite. Are they true to the story and in
    natural Persian? Does the rewrite keep a link to the source?

    Expected result: No invented facts. No English left over, except names. The rewrite is short
    and ready to post.

## Part 9. Daily cap message

The cap is 30 calls per day for each user (question, summary, notes and rewrite; `چرا مهم است؟` and
a repeated summary or notes on the same story do not count). A normal tester cannot reach it by chance.
Do this part only if the owner asks. It uses up the account's calls for the day.

1. Open `من` and read the usage line.

   Expected result: The line reads `دستیار: N از ۳۰ کار امروز`.

2. Run `خلاصه کن` or `جزوه‌اش کن` on different stories, one after another, until the usage line
   reaches `۳۰ از ۳۰`.

   Expected result: Each new action raises the number by one.

3. Run one more new action on a story that you did not use before.

   Expected result: A red message `سهمیهٔ روزانهٔ شما تمام شده است. فردا دوباره تلاش کنید.`
   appears in the result. The usage number stays `۳۰`.

4. Run `چرا این مطلب مهم است؟` on any story.

   Expected result: It still works (no call is used).

5. Run an action that you ran before on a story (for example `خلاصه کن`).

   Expected result: The stored answer still appears.

## Part 10. Project page, settings and new project

Open a project that you own. Select `منابع` near the title. The page is `/feed/p/<project>/settings`.

1. Look at the page.

   Expected result: The page shows the project name, the switch `نمایش پروژه` (`خصوصی` /
   `عمومی`), the topic with `ویرایش`, numbers for this week (`مطلب این هفته`, `برگزیدهٔ این هفته`,
   `نگه داشتی`), the list `دنبال می‌کنم` with `N منبع`, the paste field, the block
   `پیشنهاد از فهرست متافید`, and `تنظیم‌های این پروژه`.

2. Select `ویرایش` on the topic. Replace the text with fewer than 10 characters. Select `ذخیره`.

   Expected result: The message `موضوع باید بین ۱۰ تا ۵۰۰ نویسه باشد.` shows, or `ذخیره` is
   disabled. The old topic stays.

3. Enter a valid topic. Select `ذخیره`.

   Expected result: The new topic shows. Reload: it is still there.

4. Look at one source in `دنبال می‌کنم`.

   Expected result: It shows a name and a line like `N مطلب این هفته · M برگزیده`.

5. Paste `not a link` in the field `نشانی سایت، کانال یا فید را اینجا بچسبان`. Select `افزودن`.

   Expected result: The message `یک نشانی http یا https معتبر وارد کن.` shows.

6. Paste the address of a real RSS feed. Select `افزودن`.

   Expected result: The source is added to the list.

7. Select the source menu (`گزینه‌های منبع`) of that source. Select `حذف منبع`.

   Expected result: A dialog asks `حذف «<name>»؟`.

8. Select `انصراف`.

   Expected result: The dialog closes. The source stays.

9. Repeat step 7. Select `بله، حذف شود`.

   Expected result: The source leaves the list.

10. Look at `پیشنهاد از فهرست متافید` (the sources are ranked by the topic). Select `دنبال کن`
    on one source.

    Expected result: The source is added to `دنبال می‌کنم`.

11. **JUDGE.** Are the suggested sources about the topic of the project?

    Expected result: Most of the first suggestions fit the topic.

12. Under `تنظیم‌های این پروژه`, switch off `از بیرون منبع‌هایم هم بیاور`. Reload.

    Expected result: The switch stays off.

13. Select `کمتر` three times under `شمار برگزیدهٔ هر روز`.

    Expected result: The number goes down by one each time. It stops at 3 and `کمتر` is then
    disabled. `بیشتر` stops at 15.

14. Switch off `در فید همه نشان بده`. Open `همه`.

    Expected result: Stories of this project are not in the combined feed. They are in the
    project's own tab.

15. Switch on the two switches again. Set the number back.

    Expected result: The settings are as before.

16. Select `عمومی` and then `خصوصی` in `نمایش پروژه`.

    Expected result: The choice changes each time and stays after a reload.

17. New project. Desktop: select `پروژهٔ تازه` in the sidebar. Phone: no button leads there, so
    open `https://getmirza.ir/feed/new`. Look at the page.

    Expected result: The page shows the fields `نام پروژه`, `موضوع` (label
    `دربارهٔ چه می‌خواهی باخبر بمانی؟`), the switch `نمایش پروژه`, a list of sources named
    `این منبع‌ها را برایت پیدا کردیم`, the paste field and the button `فید را بساز`.

18. Select `فید را بساز` with empty fields.

    Expected result: Messages show for the name and the topic and for the missing source
    (`دست‌کم یک منبع انتخاب کن یا نشانی بچسبان.`). No project is created.

19. Enter a name of 3 to 80 characters. Enter a specific topic of 10 to 500 characters.

    Expected result: The topic help text and sources list update. Sources fit the topic.

20. Check two or more sources. Select `فید را بساز`.

    Expected result: The button shows a progress mark. Then the new project's page opens and
    shows `در حال ساخت فید امروز…`.

21. Wait until the build ends (a few minutes).

    Expected result: Story rows appear. If the page shows `ساخت فید انجام نشد.`, select
    `دوباره تلاش کن` once. If it fails again, report it.

22. Open a public project of another user, if one exists (a link given by the owner).

    Expected result: The page shows `این پروژه عمومی است و فقط می‌توانی ببینی‌اش.` Settings cannot
    be changed. If no such project exists, write "not testable".

23. Select `حذف پروژه` on a project that you created for this test.

    Expected result: A dialog asks to type the project name. `حذف پروژه` stays disabled until
    the name is typed exactly. After you confirm, the project is gone and the feed opens.

## Part 11. Me page

1. Phone: select `من` in the bottom bar. Desktop: open `https://getmirza.ir/feed/me`.

   Expected result: The page shows `نگه‌داشته‌ها`, the usage block, and the block `حساب`.

2. Look at `نگه‌داشته‌ها`.

   Expected result: Stories you kept in part 5 are listed, newest first. Chips `همه` and your
   project names (group `پروژه`) filter the list.

3. Select a project chip.

   Expected result: Only stories kept in that project are shown.

4. If a button `بیشتر` is shown, select it.

   Expected result: More stories are added. If it is not shown, write "not testable".

5. Select a story.

   Expected result: Its post page opens.

6. In a test account with nothing kept, open `من`.

   Expected result: The text `هنوز چیزی نگه نداشته‌ای.` and a link `رفتن به فید`. If the
   account has kept stories, write "not testable".

7. Look at the usage block.

   Expected result: The text `دستیار: N از ۳۰ کار امروز` and a bar. N matches the number of new
   assistant actions you ran today (part 8 and part 9).

8. Look at the block `حساب`.

   Expected result: It shows `حساب میرزا` and `همان حساب سایت و اپ‌های میرزا`. Select `مدیریت`:
   the Mirza account page opens.

## Part 12. Not found and sign-out

1. Open `https://getmirza.ir/feed/nothing-here`.

   Expected result: The page shows `صفحه پیدا نشد` and a link `بازگشت به صفحهٔ اصلی`.

2. Open the feed in a private window that is not signed in.

   Expected result: The page shows `ورود با حساب میرزا`. No story is shown.

## Phase 1 limits (not bugs)

The version does not have comments, reshare, friends, public like counts, translation, saved
notes, a Mirza library, new-source discovery, YouTube, Telegram channels or a subscription. No
button for them is shown. If you see one, report it.

## Report a problem

Send these items for every failed step:

1. The part and step number (for example "part 8, step 4").
2. The width: 390 px or 1280 px.
3. The browser and its version.
4. A screenshot.
5. The story title and the project name.
6. The time of the failure and the `x-trace-id` response header of the failed request, if you
   can read it in the network panel of the browser. The owner uses it to read the logs
   (`docs/v1/RUNBOOK.md`, "Read logs by trace ID").
7. For **JUDGE** parts: one sentence on what you disliked, and what you expected.

## Sign-off

| Part | 390 px | 1280 px | Notes |
|---|---|---|---|
| 1 Combined feed | | | |
| 2 Project feed | | | |
| 3 Source items | | | |
| 4 Like | | | |
| 5 Keep | | | |
| 6 Reject and read mark | | | |
| 7 Post page | | | |
| 8 Assistant | | | |
| 9 Daily cap | | | |
| 10 Project page | | | |
| 11 Me page | | | |
| 12 Not found, sign-out | | | |
