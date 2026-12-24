import express, { Request, Response } from 'express';
import { errorHandler } from './middleware/errors';
import { appointmentsRouter } from './routes/appointments';
import { doctorsRouter } from './routes/doctors';
import { patientsRouter } from './routes/patients';

function healthCheck(_req: Request, res: Response) {
  res.json({ ok: true });
}

export const app = express();

app.use(express.json());
app.get('/healthz', healthCheck);
app.use('/api/patients', patientsRouter);
app.use('/api/appointments', appointmentsRouter);
app.use('/api/doctors', doctorsRouter);
app.use(errorHandler);
