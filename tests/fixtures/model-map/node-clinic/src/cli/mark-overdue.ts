#!/usr/bin/env node
import { prisma } from '../db';
import { markOverdueInvoices, overdueContacts } from '../repositories/reports.repository';
import { sendSms } from '../services/notifications';

async function main() {
  const notify = process.argv.includes('--notify');
  const updated = await markOverdueInvoices(new Date());
  console.log(`${updated} invoice(s) marked overdue`);

  if (notify) {
    for (const row of await overdueContacts()) {
      await sendSms(row.phone, `Invoice ${row.invoiceId} is overdue`);
    }
  }
}

main()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(() => prisma.$disconnect());
