"use client";

import { useContext } from "react";
import { cn } from "@/lib/utils";
import { Volume, Volume1, Volume2 } from "lucide-react";

import { usePronunciation } from "@/app/hooks/usePronunciation";
import { DefinitionPlayback } from "./DefinitionPlayback";


type PronounceProps = {
  text: string;
  label: string;
  iconOnly?: boolean;
  tgtLang: string;
  className?: string;
  iconClassName?: string;
}


function DotsIcon({ className }: { className?: string }) {
  return (
    <span 
      className={cn(
        "inline-flex items-end gap-[2px]",
        className
      )}
      aria-hidden="true"
    >
      <span className="dot h-1 w-[3px] rounded-full" />
      <span className="dot h-1 w-[3px] rounded-full" />
      <span className="dot h-1 w-[3px] rounded-full" />
    </span>
  );
}


function EqualizerIcon({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-end gap-[2px]",
        className
      )}
      aria-hidden="true"
    >
      <span className="eq-bar h-1 w-[3px] rounded-full" />
      <span className="eq-bar h-3 w-[3px] rounded-full" />
      <span className="eq-bar h-2 w-[3px] rounded-full" />
    </span>
  );
}


function HoverVolumeCycle({ className }: { className?: string }) {
  return (
    <span className={cn("relative inline-block", className)} aria-hidden="true">
      <Volume  className={cn("vol-cycle vol-cycle-0 absolute inset-0", className)} />
      <Volume1 className={cn("vol-cycle vol-cycle-1 absolute inset-0", className)} />
      <Volume2 className={cn("vol-cycle vol-cycle-2 absolute inset-0", className)} />
    </span>
  );
}


export function PronounceButton(props: PronounceProps) {
  const shared = useContext(DefinitionPlayback);
  return shared
    ? <PronounceControl {...props} {...shared} fixedRate={1} />
    : <StandalonePronounceButton {...props} />;
}

function StandalonePronounceButton(props: PronounceProps) {
  const player = usePronunciation();
  return <PronounceControl {...props} player={player} />;
}

function PronounceControl({
  player,
  wordIndex,
  fixedRate,
  text,
  label,
  iconOnly,
  tgtLang,
  className,
  iconClassName,
}: PronounceProps & { player: ReturnType<typeof usePronunciation>; wordIndex?: number; fixedRate?: 1 }) {
  const key = `${wordIndex}:word:${tgtLang}:${text}`;
  const speed = fixedRate ?? player.speed;
  const active = player.activeKey === key;

  return (
    <button
      type="button"
      aria-label={speed === 1 ? label : `${label} · ${speed}×`}
      aria-pressed={active}
      onClick={(e) => {
        // Keep this control from triggering the card's own click handler.
        e.stopPropagation();
        if (active) player.stop();
        else void player.play(text, tgtLang, undefined, key, fixedRate);
      }}
      className={cn(`
        group
        inline-flex items-center gap-2 w-fit
        rounded-2xl border border-border
        px-3 py-2
        transition-colors
        hover:bg-muted/40
        cursor-pointer
      `, className)}
    >
      <span
        className={cn(iconOnly && "sr-only", `
          text-muted-foreground
          transition-colors
          group-hover:text-foreground
        `)}
      >
        {label}
      </span>

      {/* Play / Loading / Playing Icons */}
      <span
        className="
          inline-flex items-center justify-center
          text-muted-foreground
          transition-colors
          group-hover:text-foreground
        "
      >
        {active && player.playing ? (
          <HoverVolumeCycle className={iconClassName}/>
        ) : (
          <Volume2 className={iconClassName}/>
        )}
      </span>
      {speed !== 1 && <span className="text-xs tabular-nums">{speed}×</span>}
    </button>
  );
}
