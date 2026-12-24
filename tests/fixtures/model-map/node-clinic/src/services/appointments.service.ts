import { prisma } from '../db';
import { HttpError } from '../middleware/errors';
import { reminderQueue } from '../queues/reminder.queue';

interface BookingInput {
  doctorId: string;
  patientId: string;
  startsAt: string;
  reason?: string;
}

export async function bookAppointment(input: BookingInput) {
  const startsAt = new Date(input.startsAt);
  const clash = await prisma.appointment.findUnique({
    where: { doctorId_startsAt: { doctorId: input.doctorId, startsAt } },
  });
  if (clash) throw new HttpError(409, 'Slot already booked');

  const appointment = await prisma.appointment.create({
    data: { doctorId: input.doctorId, patientId: input.patientId, startsAt, reason: input.reason },
  });
  await reminderQueue.add('confirmation', { appointmentId: appointment.id });
  return appointment;
}

export function completeAppointment(id: string, amountCents: number) {
  const dueAt = new Date(Date.now() + 14 * 24 * 60 * 60 * 1000);
  return prisma.appointment.update({
    where: { id },
    data: { status: 'COMPLETED', invoice: { create: { amountCents, dueAt } } },
    include: { invoice: true },
  });
}

export async function cancelAppointment(id: string) {
  await prisma.appointment.update({ where: { id }, data: { status: 'CANCELLED' } });
}
