// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { UnitArm } from "../types/api";
import { describeChanges } from "./logic";
import { MiniBoard } from "./MiniBoard";

/** The arms of one unit side by side: the original position and its constructed variants. */
export function UnitArms({
  unitId,
  arms,
  order,
  meta,
}: {
  unitId: string;
  arms: Record<string, Pick<UnitArm, "fen" | "changed">>;
  order: string[];
  meta?: string;
}) {
  return (
    <div className="unit">
      <p className="unit__head small mono">
        {unitId}
        {meta ? ` · ${meta}` : ""}
      </p>
      <div className="unit__arms">
        {order.map((armId) => {
          const arm = arms[armId];
          if (!arm) return null;
          return (
            <MiniBoard
              key={armId}
              id={`${unitId}-${armId}`}
              fen={arm.fen}
              label={armId}
              caption={describeChanges(arm.changed)}
              highlight={Object.keys(arm.changed)}
            />
          );
        })}
      </div>
    </div>
  );
}
