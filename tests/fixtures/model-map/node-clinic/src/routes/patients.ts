import { NextFunction, Request, Response, Router } from 'express';
import { prisma } from '../db';
import { HttpError } from '../middleware/errors';

export const patientsRouter = Router();

async function listPatients(req: Request, res: Response, next: NextFunction) {
  try {
    const phone = typeof req.query.phone === 'string' ? req.query.phone : undefined;
    res.json(await prisma.patient.findMany({ where: { phone }, take: 50 }));
  } catch (err) {
    next(err);
  }
}

async function getPatient(req: Request, res: Response, next: NextFunction) {
  try {
    const patient = await prisma.patient.findUnique({
      where: { id: req.params.id },
      include: { profile: true, prescriptions: true },
    });
    if (!patient) throw new HttpError(404, 'Patient not found');
    res.json(patient);
  } catch (err) {
    next(err);
  }
}

async function createPatient(req: Request, res: Response, next: NextFunction) {
  try {
    const { fullName, phone, dateOfBirth } = req.body;
    const patient = await prisma.patient.create({
      data: { fullName, phone, dateOfBirth: new Date(dateOfBirth) },
    });
    res.status(201).json(patient);
  } catch (err) {
    next(err);
  }
}

async function upsertProfile(req: Request, res: Response, next: NextFunction) {
  try {
    const { bloodType, allergies } = req.body;
    const profile = await prisma.medicalProfile.upsert({
      where: { patientId: req.params.id },
      update: { bloodType, allergies },
      create: { patientId: req.params.id, bloodType, allergies },
    });
    res.json(profile);
  } catch (err) {
    next(err);
  }
}

patientsRouter.get('/', listPatients);
patientsRouter.post('/', createPatient);
patientsRouter.get('/:id', getPatient);
patientsRouter.put('/:id/profile', upsertProfile);
