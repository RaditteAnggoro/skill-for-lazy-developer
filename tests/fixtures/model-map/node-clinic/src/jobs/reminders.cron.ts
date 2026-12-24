import cron from 'node-cron';
import { prisma } from '../db';
import { reminderQueue } from '../queues/reminder.queue';

async function enqueueTomorrowReminders() {
  const from = new Date();
  from.setDate(from.getDate() + 1);
  from.setHours(0, 0, 0, 0);
  const to = new Date(from);
  to.setDate(to.getDate() + 1);

  const upcoming = await prisma.appointment.findMany({
    where: { status: 'BOOKED', startsAt: { gte: from, lt: to } },
    select: { id: true },
  });
  for (const { id } of upcoming) {
    await reminderQueue.add('day-before', { appointmentId: id });
  }
}

export function scheduleReminders() {
  cron.schedule('0 17 * * *', enqueueTomorrowReminders);
}
