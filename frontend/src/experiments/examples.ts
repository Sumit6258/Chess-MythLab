// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Example research questions shown on Home and in Experiments. A question is
// offered as buildable only when a template exists for it (the ask text is
// parsed by the Myth Compiler); the rest are labelled as in development.

export type Status = "available" | "partial" | "planned";

export const EXAMPLE_QUESTIONS: { question: string; method: string; status: Status; ask?: string }[] = [
  {
    question: "Is the bishop pair stronger than two knights?",
    method: "Real positions where one side has both bishops, compared with the same positions after the bishops become knights.",
    status: "available",
    ask: "Is the bishop pair better than two knights in open middlegames?",
  },
  {
    question: "Is a knight on the rim dim?",
    method: "Real positions with a knight on the edge, compared with the knight moved to the nearest central square.",
    status: "available",
    ask: "Is a knight on the rim dim?",
  },
  {
    question: "Does an isolated queen's pawn give attacking chances?",
    method: "Needs a pawn-structure template.",
    status: "planned",
  },
  {
    question: "How much does the pawn shield in front of the king matter?",
    method: "Needs a king-safety template.",
    status: "planned",
  },
];
