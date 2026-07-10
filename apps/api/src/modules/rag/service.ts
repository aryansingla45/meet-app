import { prisma } from "@meet/database";
import Anthropic from "@anthropic-ai/sdk";
import { anthropicConfigured, env } from "../../config/env.js";
import { chunkText, cosineSimilarity, embedText } from "./embeddings.js";

export async function generateMeetingNotes(input: {
  title: string;
  transcript?: string;
  description?: string;
}): Promise<string> {
  const source = [input.description, input.transcript]
    .filter(Boolean)
    .join("\n\n");

  if (!source.trim()) {
    return `## ${input.title}\n\nNo transcript or description provided.`;
  }

  if (anthropicConfigured()) {
    try {
      const client = new Anthropic({ apiKey: env.anthropicApiKey });
      const message = await client.messages.create({
        model: "claude-3-5-sonnet-latest",
        max_tokens: 1200,
        messages: [
          {
            role: "user",
            content: `Summarize this meeting into concise notes with sections: Summary, Decisions, Action Items, Open Questions.\n\nTitle: ${input.title}\n\nContent:\n${source.slice(0, 12000)}`,
          },
        ],
      });
      const block = message.content.find((c) => c.type === "text");
      if (block && block.type === "text") return block.text;
    } catch {
      // fall through
    }
  }

  const lines = source.split(/\n+/).filter(Boolean).slice(0, 12);
  return [
    `## ${input.title}`,
    "",
    "### Summary",
    lines[0] ?? "Discussion captured from provided content.",
    "",
    "### Key points",
    ...lines.slice(0, 6).map((l) => `- ${l.slice(0, 180)}`),
    "",
    "### Action items",
    "- Follow up on open discussion points",
  ].join("\n");
}

export async function indexNote(params: {
  userId: string;
  meetingNoteId: string;
  title: string;
  content: string;
}) {
  const chunks = chunkText(`${params.title}\n${params.content}`);
  await prisma.knowledgeChunk.deleteMany({
    where: { meetingNoteId: params.meetingNoteId },
  });

  for (const content of chunks) {
    const embedding = await embedText(content);
    await prisma.knowledgeChunk.create({
      data: {
        userId: params.userId,
        meetingNoteId: params.meetingNoteId,
        content,
        embeddingJson: embedding,
        metadataJson: { title: params.title },
      },
    });
  }

  return { chunks: chunks.length };
}

export async function searchKnowledge(
  userId: string,
  query: string,
  topK = 5,
) {
  const queryEmbedding = await embedText(query);
  const chunks = await prisma.knowledgeChunk.findMany({
    where: { userId },
    take: 200,
    orderBy: { createdAt: "desc" },
    include: {
      meetingNote: { select: { id: true, title: true, createdAt: true } },
    },
  });

  return chunks
    .map((chunk) => {
      const embedding = chunk.embeddingJson as number[];
      return {
        id: chunk.id,
        content: chunk.content,
        score: cosineSimilarity(queryEmbedding, embedding),
        meetingNote: chunk.meetingNote,
        metadata: chunk.metadataJson,
      };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, topK);
}

export async function answerWithRag(userId: string, question: string) {
  const hits = await searchKnowledge(userId, question, 5);
  const context = hits
    .map(
      (h, i) =>
        `[${i + 1}] (${h.meetingNote?.title ?? "Note"}, score=${h.score.toFixed(2)})\n${h.content}`,
    )
    .join("\n\n");

  if (!hits.length) {
    return {
      answer:
        "I don't have indexed meeting notes yet. Create notes from a transcript first.",
      sources: [],
    };
  }

  if (anthropicConfigured()) {
    try {
      const client = new Anthropic({ apiKey: env.anthropicApiKey });
      const message = await client.messages.create({
        model: "claude-3-5-sonnet-latest",
        max_tokens: 800,
        system:
          "Answer using only the provided meeting context. Cite sources by number. If unsure, say so.",
        messages: [
          {
            role: "user",
            content: `Context:\n${context}\n\nQuestion: ${question}`,
          },
        ],
      });
      const block = message.content.find((c) => c.type === "text");
      if (block && block.type === "text") {
        return { answer: block.text, sources: hits };
      }
    } catch {
      // fall through
    }
  }

  return {
    answer: `Based on your notes:\n\n${hits
      .slice(0, 3)
      .map((h) => `• ${h.content.slice(0, 220)}`)
      .join("\n")}`,
    sources: hits,
  };
}
