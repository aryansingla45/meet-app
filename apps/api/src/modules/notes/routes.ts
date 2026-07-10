import { Router } from "express";
import { z } from "zod";
import { prisma } from "@meet/database";
import { requireAuth } from "../../middleware/auth.js";
import { AppError, validateBody } from "../../middleware/error.js";
import {
  answerWithRag,
  generateMeetingNotes,
  indexNote,
  searchKnowledge,
} from "../rag/service.js";

export const notesRouter = Router();

notesRouter.use(requireAuth);

const createNoteSchema = z.object({
  title: z.string().min(1).max(300),
  transcript: z.string().max(100_000).optional(),
  description: z.string().max(20_000).optional(),
  eventId: z.string().uuid().optional(),
  content: z.string().max(50_000).optional(),
});

const askSchema = z.object({
  question: z.string().min(1).max(2000),
});

notesRouter.get("/", async (req, res, next) => {
  try {
    const notes = await prisma.meetingNote.findMany({
      where: { userId: req.user!.id },
      orderBy: { createdAt: "desc" },
      take: 50,
      select: {
        id: true,
        title: true,
        source: true,
        eventId: true,
        createdAt: true,
        updatedAt: true,
      },
    });
    res.json({ notes });
  } catch (err) {
    next(err);
  }
});

notesRouter.post("/ask", validateBody(askSchema), async (req, res, next) => {
  try {
    const result = await answerWithRag(req.user!.id, req.body.question);
    res.json(result);
  } catch (err) {
    next(err);
  }
});

notesRouter.post("/search", validateBody(askSchema), async (req, res, next) => {
  try {
    const hits = await searchKnowledge(req.user!.id, req.body.question, 8);
    res.json({ hits });
  } catch (err) {
    next(err);
  }
});

notesRouter.post("/", validateBody(createNoteSchema), async (req, res, next) => {
  try {
    const content =
      req.body.content ??
      (await generateMeetingNotes({
        title: req.body.title,
        transcript: req.body.transcript,
        description: req.body.description,
      }));

    const note = await prisma.meetingNote.create({
      data: {
        userId: req.user!.id,
        eventId: req.body.eventId,
        title: req.body.title,
        content,
        transcript: req.body.transcript,
        source: req.body.transcript ? "transcript" : "manual",
      },
    });

    const indexed = await indexNote({
      userId: req.user!.id,
      meetingNoteId: note.id,
      title: note.title,
      content: note.content,
    });

    res.status(201).json({ note, indexed });
  } catch (err) {
    next(err);
  }
});

notesRouter.get("/:id", async (req, res, next) => {
  try {
    const note = await prisma.meetingNote.findFirst({
      where: { id: req.params.id, userId: req.user!.id },
    });
    if (!note) throw new AppError(404, "not_found", "Note not found");
    res.json({ note });
  } catch (err) {
    next(err);
  }
});
