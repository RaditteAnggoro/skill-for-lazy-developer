import { app } from './app';
import { scheduleReminders } from './jobs/reminders.cron';

const port = Number(process.env.PORT ?? 3000);

scheduleReminders();

app.listen(port, () => {
  console.log(`clinic api listening on ${port}`);
});
