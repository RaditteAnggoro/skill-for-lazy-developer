export async function sendSms(phone: string, message: string): Promise<void> {
  // The real gateway is wired in at deploy time; locally we only log.
  console.log(`sms to ${phone}: ${message}`);
}
