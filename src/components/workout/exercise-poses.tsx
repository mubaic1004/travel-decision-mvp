"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

import type { ExerciseDemo } from "@/lib/workout/exercise-media";

const CIRCLED = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧"];

// Short forms for the two default labels; custom labels are shown whole
// (and ellipsised by CSS if they don't fit the button).
const SHORT_LABEL: Record<string, string> = { 起始姿势: "起始", 动作到位: "到位" };

/**
 * How long each pose stays on screen. Two-pose moves hold longer so the
 * start/end contrast sinks in; multi-phase moves (burpee: six phases)
 * step faster so one full rep still fits in under eight seconds.
 */
const holdMs = (count: number) => (count <= 2 ? 1900 : 1250);

/**
 * Cycles through the phases while the element is on screen and not held.
 * Pauses off-screen (the move library renders 48 players at once) and
 * never auto-advances for people who asked for reduced motion.
 */
function usePhaseCycle(count: number, hold: number | null) {
  const ref = useRef<HTMLElement | null>(null);
  const [index, setIndex] = useState(0);
  const [visible, setVisible] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(query.matches);
    const onChange = () => setReducedMotion(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    const node = ref.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(entry.isIntersecting),
      { threshold: 0.2 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const playing = hold === null && visible && !reducedMotion && count > 1;

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(
      () => setIndex((value) => (value + 1) % count),
      holdMs(count),
    );
    return () => window.clearInterval(timer);
  }, [count, playing]);

  return { ref, shown: hold ?? index, setIndex };
}

/**
 * The exercise's key poses crossfaded slowly, the current phase always
 * labelled. Tapping a pose below the stage freezes on it; tapping it again
 * resumes from there.
 *
 * Replaces the original GIFs, whose in-between frames were rendered
 * independently (the figure jumped around) and whose key in-between phases
 * flashed by in 120ms.
 */
export function ExercisePoses({
  demo,
  priority = false,
}: {
  demo: ExerciseDemo;
  priority?: boolean;
}) {
  const [hold, setHold] = useState<number | null>(null);
  const { ref, shown, setIndex } = usePhaseCycle(demo.phases.length, hold);
  const many = demo.phases.length > 2;

  const toggle = (index: number) => {
    if (hold === index) {
      setIndex(index);
      setHold(null);
    } else {
      setHold(index);
    }
  };

  return (
    <div className={many ? "pose-player is-sequence" : "pose-player"}>
      <div
        className="pose-stage"
        ref={(node) => {
          ref.current = node;
        }}
        role="img"
        aria-label={demo.alt}
      >
        <PoseImages demo={demo} priority={priority} shown={shown} sizes="(max-width: 720px) 92vw, 520px" />

        <span className="pose-phase" data-first={shown === 0 || undefined} aria-live="off">
          {CIRCLED[shown]} {demo.phases[shown]?.label}
          {many && (
            <small>
              {shown + 1}/{demo.phases.length}
            </small>
          )}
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

      <div
        className="pose-steps"
        style={{ "--pose-count": demo.phases.length } as React.CSSProperties}
      >
        {demo.phases.map((phase, index) => (
          <button
            aria-label={`${CIRCLED[index]} ${phase.label}${hold === index ? "（已定格，点击继续播放）" : "（点击定格）"}`}
            aria-pressed={hold === index}
            className="pose-step"
            data-current={shown === index || undefined}
            key={phase.src}
            type="button"
            onClick={() => toggle(index)}
          >
            <span className="pose-step-thumb">
              <Image alt="" fill sizes="64px" src={phase.src} unoptimized />
            </span>
            <span className="pose-step-copy">
              <strong>
                {CIRCLED[index]} {many ? "" : (SHORT_LABEL[phase.label] ?? phase.label)}
              </strong>
              {!many && <small>{hold === index ? "点击继续播放" : "点击定格"}</small>}
            </span>
          </button>
        ))}
      </div>
      {many && (
        <p className="pose-steps-hint">
          {hold === null ? "共 " + demo.phases.length + " 步，点任一步定格" : "已定格，再点一次继续播放"}
        </p>
      )}
    </div>
  );
}

/** Tiny looping preview for lists: same crossfade, no controls. */
export function PoseLoop({ demo }: { demo: ExerciseDemo }) {
  const { ref, shown } = usePhaseCycle(demo.phases.length, null);
  return (
    <span
      className="pose-stage pose-stage-mini"
      aria-hidden="true"
      ref={(node) => {
        ref.current = node;
      }}
    >
      <PoseImages demo={demo} shown={shown} sizes="96px" />
    </span>
  );
}

function PoseImages({
  demo,
  priority = false,
  shown,
  sizes,
}: {
  demo: ExerciseDemo;
  priority?: boolean;
  shown: number;
  sizes: string;
}) {
  return (
    <>
      {demo.phases.map((phase, index) => (
        <Image
          alt=""
          className="pose-img"
          data-on={index === shown || undefined}
          fill
          key={phase.src}
          priority={priority && index === 0}
          sizes={sizes}
          src={phase.src}
          unoptimized
        />
      ))}
    </>
  );
}
