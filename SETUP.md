# Set up your morning internship search

It runs on GitHub's computers, so yours can be off. It's free.

1. **Make an account** at github.com with an email you check every day.
2. **Make the repository.** Click **+** at the top right, then **New repository**. Name it `internship-finder`, choose **Private**, and click **Create repository**.
3. **Upload the files.** On the next page, click **uploading an existing file**. Unzip this folder, open it, and drag everything inside it onto the page. Click **Commit changes**.
4. **Add the schedule.** Click **Add file**, then **Create new file**. In the name box, type `.github/workflows/daily.yml` exactly. Open `PASTE-THIS.txt`, copy all of it, paste it in, and click **Commit changes**. If GitHub says that file is already there, you can skip this step.
5. **Test it.** Click the **Actions** tab, then **Morning internship search**, then **Run workflow**. A green check means it worked.
6. **Check your email settings.** Click your picture, then **Settings**, then **Notifications**, and make sure email is on for "Participating, @mentions and custom".

You'll get an email on days when there's something new or a deadline is close. No email means nothing changed.

## Changing what it looks for

- `settings.json` has the words it keeps, the words it skips, the firms you already applied to and the points it gives each thing.
- `calendar.csv` has the dates it warns you about. Add a row for anything you don't want to miss.

## Running it on your own computer

Open Terminal in this folder and run `python3 find.py`. The results go in `data/roles.csv`, which opens in Excel.
