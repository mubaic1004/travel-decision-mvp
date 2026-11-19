"use client";

import Image from "next/image";
import { useState } from "react";

import type { ExerciseDemo } from "@/lib/workout/exercise-media";

type Hold = "a" | "b" | null;

const PHASES = [
  { key: "a", short: "① 起始", long: "① 起始姿势" },
  { key: "b", short: "② 到位", long: "② 动作到位" },
] as const;

/**
 * Two key poses crossfaded slowly, with the current phase always labelled.
 *
 * Replaces the original 8-frame GIFs, whose in-between frames were rendered
 * independently and made the figure jump around. Tapping a pose below the
 * stage freezes on it; tapping it again resumes the loop.
 */
export function ExercisePoses({
  demo,
  priority = false,
  className = "",
}: {
  demo: ExerciseDemo;
  priority?: boolean;
  className?: string;
}) {
  const [hold, setHold] = useState<Hold>(null);
  const toggle = (key: "a" | "b") => setHold((current) => (current === key ? null : key));

  return (
    <div className={`pose-player ${className}`}>
      <div
        className="pose-stage"
        data-hold={hold ?? undefined}
        role="img"
        aria-label={demo.alt}
      >
        <PoseImages demo={demo} priority={priority} sizes="(max-width: 720px) 92vw, 520px" />

        <span className="pose-phase" aria-hidden="true">
          {PHASES.map((phase) => (
            <span className={`pose-phase-${phase.key}`} key={phase.key}>
              {phase.long}
            </span>
          ))}
        </span>

        <a
          className="pose-video"
          href={demo.videoUrl}
          target="_blank"
          rel="noopener noreferrer"
        >
          真人视频 ↗
        </a>
      </div>

      <div className="pose-steps">
        {PHASES.flatMap((phase, index) => [
          index > 0 ? (
            <span className="pose-step-arrow" aria-hidden="true" key="arrow">
              ⇄
            </span>
          ) : null,
          <button
            aria-pressed={hold === phase.key}
            className="pose-step"
            key={phase.key}
            type="button"
            onClick={() => toggle(phase.key)}
          >
            <span className="pose-step-thumb">
              <Image
                alt=""
                fill
                sizes="48px"
                src={phase.key === "a" ? demo.poseA : demo.poseB}
                unoptimized
              />
            </span>
            <span className="pose-step-copy">
              <strong>{phase.short}</strong>
              <small>{hold === phase.key ? "点击继续播放" : "点击定格"}</small>
            </span>
          </button>,
        ])}
      </div>
    </div>
  );
}

/** Tiny looping preview for lists: same crossfade, no controls. */
export function PoseLoop({ demo }: { demo: ExerciseDemo }) {
  return (
    <span className="pose-stage pose-stage-mini" aria-hidden="true">
      <PoseImages demo={demo} sizes="96px" />
    </span>
  );
}

function PoseImages({
  demo,
  priority = false,
  sizes,
}: {
  demo: ExerciseDemo;
  priority?: boolean;
  sizes: string;
}) {
  return (
    <>
      <Image
        alt=""
        className="pose-img pose-a"
        fill
        priority={priority}
        sizes={sizes}
        src={demo.poseA}
        unoptimized
      />
      <Image
        alt=""
        className="pose-img pose-b"
        fill
        priority={priority}
        sizes={sizes}
        src={demo.poseB}
        unoptimized
      />
    </>
  );
}
