import { Job, Worker } from 'bullmq';
import { prisma } from '../db';
import { connection } from '../queues/reminder.queue';
import { sendSms } from '../services/notifications';

async function processReminder(job: Job<{ appointmentId: string }>) {
  const appointment = await prisma.appointment.findUnique({
    where: { id: job.data.appointmentId },
    include: { patient: true },
  });
  if (!appointment || appointment.status !== 'BOOKED') return;

  await sendSms(
    appointment.patient.phone,
    `Your appointment is on ${appointment.startsAt.toISOString()}`,
  );
}

export const reminderWorker = new Worker('reminders', processReminder, { connection });
