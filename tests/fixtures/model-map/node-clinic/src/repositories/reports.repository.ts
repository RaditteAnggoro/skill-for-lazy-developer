import { prisma } from '../db';

export function dailySchedule(day: Date) {
  const next = new Date(day.getTime() + 24 * 60 * 60 * 1000);
  return prisma.$queryRaw`
    SELECT a.id, a.starts_at, a.status, u.full_name AS doctor_name, p.full_name AS patient_name, p.phone
    FROM appointments a
    JOIN doctors d ON d.id = a.doctor_id
    JOIN users u ON u.id = d.user_id
    JOIN patients p ON p.id = a.patient_id
    WHERE a.starts_at >= ${day} AND a.starts_at < ${next}
    ORDER BY a.starts_at
  `;
}

export function prescriptionsByDoctor(doctorId: string) {
  return prisma.$queryRaw`
    SELECT rx.id, rx.medication, rx.dosage, rx."issuedAt", u.full_name AS prescriber
    FROM "Prescription" rx
    JOIN doctors d ON d.id = rx."prescribedById"
    JOIN users u ON u.id = d.user_id
    WHERE d.id = ${doctorId}
    ORDER BY rx."issuedAt" DESC
  `;
}

export function overdueContacts() {
  return prisma.$queryRaw<{ invoiceId: string; phone: string; amountCents: number }[]>`
    SELECT i.id AS "invoiceId", p.phone, i.amount_cents AS "amountCents"
    FROM invoices i
    JOIN appointments a ON a.id = i.appointment_id
    JOIN patients p ON p.id = a.patient_id
    WHERE i.status = 'OVERDUE'
  `;
}

export function markOverdueInvoices(asOf: Date) {
  return prisma.$executeRaw`
    UPDATE invoices
    SET status = 'OVERDUE'
    WHERE status = 'ISSUED' AND due_at < ${asOf}
  `;
}
