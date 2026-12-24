import { NextFunction, Request, Response, Router } from 'express';
import { prisma } from '../db';
import { prescriptionsByDoctor } from '../repositories/reports.repository';

export const doctorsRouter = Router();

async function listDoctors(_req: Request, res: Response, next: NextFunction) {
  try {
    const doctors = await prisma.doctor.findMany({
      include: { user: true, specialties: true, supervisor: true },
    });
    res.json(doctors);
  } catch (err) {
    next(err);
  }
}

async function addSpecialty(req: Request, res: Response, next: NextFunction) {
  try {
    const doctor = await prisma.doctor.update({
      where: { id: req.params.id },
      data: {
        specialties: {
          connectOrCreate: { where: { name: req.body.name }, create: { name: req.body.name } },
        },
      },
      include: { specialties: true },
    });
    res.status(201).json(doctor);
  } catch (err) {
    next(err);
  }
}

async function listPrescriptions(req: Request, res: Response, next: NextFunction) {
  try {
    res.json(await prescriptionsByDoctor(req.params.id));
  } catch (err) {
    next(err);
  }
}

doctorsRouter.get('/', listDoctors);
doctorsRouter.post('/:id/specialties', addSpecialty);
doctorsRouter.get('/:id/prescriptions', listPrescriptions);
