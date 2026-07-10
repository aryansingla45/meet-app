import { describe, expect, it } from "vitest";
import { cosineSimilarity, localEmbed } from "./embeddings.js";

describe("local embeddings", () => {
  it("produces normalized vectors of fixed size", () => {
    const a = localEmbed("Q3 planning decisions reduce hiring");
    expect(a).toHaveLength(384);
    const norm = Math.sqrt(a.reduce((s, v) => s + v * v, 0));
    expect(norm).toBeCloseTo(1, 5);
  });

  it("ranks similar text higher", () => {
    const q = localEmbed("What were the Q3 planning decisions?");
    const related = localEmbed(
      "Q3 planning decisions: reduce hiring and focus on core",
    );
    const unrelated = localEmbed("Lunch menu for the cafeteria tomorrow");
    expect(cosineSimilarity(q, related)).toBeGreaterThan(
      cosineSimilarity(q, unrelated),
    );
  });
});
