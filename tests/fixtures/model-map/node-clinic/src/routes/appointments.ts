import { NextFunction, Request, Response, Router } from 'express';
import { dailySchedule } from '../repositories/reports.repository';
import { bookAppointment, cancelAppointment, completeAppointment } from '../services/appointments.service';

export const appointmentsRouter = Router();

async function getSchedule(req: Request, res: Response, next: NextFunction) {
  try {
    const day = new Date(String(req.query.day ?? new Date().toISOString().slice(0, 10)));
    res.json(await dailySchedule(day));
  } catch (err) {
    next(err);
  }
}

async function createAppointment(req: Request, res: Response, next: NextFunction) {
  try {
    res.status(201).json(await bookAppointment(req.body));
  } catch (err) {
    next(err);
  }
}

async function markCompleted(req: Request, res: Response, next: NextFunction) {
  try {
    res.json(await completeAppointment(req.params.id, Number(req.body.amountCents)));
  } catch (err) {
    next(err);
  }
}

async function removeAppointment(req: Request, res: Response, next: NextFunction) {
  try {
    await cancelAppointment(req.params.id);
    res.status(204).end();
  } catch (err) {
    next(err);
  }
}

appointmentsRouter.get('/schedule', getSchedule);
appointmentsRouter.post('/', createAppointment);
appointmentsRouter.patch('/:id/complete', markCompleted);
appointmentsRouter.delete('/:id', removeAppointment);
