# Metafeed v1 human test

Use a test account. Use a topic and RSS sources that can return current stories.

1. Open `https://feed.getmirza.ir`.

   Expected result: The page shows `ورود با حساب میرزا` if you are signed out.

2. Select `ورود با حساب میرزا` and complete sign-in.

   Expected result: The page shows `پروژه‌ها` and does not show the sign-in prompt.

3. Select `اولین پروژه را بساز` or `پروژهٔ تازه`.

   Expected result: The page shows `پروژهٔ تازه` and `مرحلهٔ ۱ از ۲: موضوع`.

4. Enter a valid `نام پروژه`.

   Expected result: The name field does not show a validation error.

5. Enter a specific `موضوع`.

   Expected result: The topic field does not show a validation error.

6. Select `بعدی`.

   Expected result: The page shows `مرحلهٔ ۲ از ۲: منبع‌ها`.

7. Select two or more feeds under `فیدهای آمادهٔ متافید`.

   Expected result: Each selected feed stays checked.

8. Select `ساخت پروژه و فید`.

   Expected result: The project page opens and shows `در حال ساخت فید…` while the run-now request runs.

9. Select `ساخت فید` if the project page offers it.

   Expected result: The page shows `در حال ساخت فید…`.

10. Wait for the run to finish.

    Expected result: At least two story cards appear. If the valid empty-feed message appears,
    report this step and repeat the test with sources that have eligible current stories.

11. Select `اضافه کن` on one story.

    Expected result: The story shows `اضافه شد`, and `بازآفرینی` becomes available.

12. Select `نخواستم` on a different story.

    Expected result: The story shows `رد شد`.

13. Select `بپرس` on a story.

    Expected result: The page shows the `پرسش شما` field and `فرستادن پرسش` button.

14. Enter a question of at least five characters.

    Expected result: The `فرستادن پرسش` button is available.

15. Select `فرستادن پرسش`.

    Expected result: A Persian answer and its source links appear below the question.

16. Select `بازآفرینی` on the story that you added.

    Expected result: The page shows `قالب`, `برداشت من`, and `ساختن`.

17. Select a format.

    Expected result: The selected format stays checked.

18. Select `ساختن`.

    Expected result: Rewritten text appears with a `کپی` button.

19. Select `کپی`.

    Expected result: The button changes to `کپی شد`, and the clipboard contains the rewritten text.

## Report a failed step

1. Record the failed step number.

   Expected result: The report identifies one step in this test.

2. Record the time with its time zone.

   Expected result: The operator can find the matching server logs.

3. Open the browser developer tools and select the failed request in the Network panel.

   Expected result: The response headers are visible.

4. Copy the `x-trace-id` response header.

   Expected result: The report contains the server trace ID. Write `no response` if no response arrived.

5. Record what you saw and what you expected.

   Expected result: The report includes the visible label, error text, or unexpected behavior.

6. Send the step number, time, trace ID, and observations to the service owner.

   Expected result: The owner has enough information to search the JSON logs.
