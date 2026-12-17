import {Lottie, type LottieAnimationData} from "@remotion/lottie";
import React, {useEffect, useState} from "react";
import {cancelRender, continueRender, delayRender, staticFile} from "remotion";

type LottieBadgeProps = {
  readonly file: string;
  readonly size?: number;
  readonly invertForDark?: boolean;
  readonly loop?: boolean;
  readonly playbackRate?: number;
  readonly tintFilter?: string;
};

export const LottieBadge: React.FC<LottieBadgeProps> = ({
  file,
  size = 44,
  invertForDark = true,
  loop = true,
  playbackRate = 1,
  tintFilter,
}) => {
  const [handle] = useState(() => delayRender(`Load Lottie: ${file}`));
  const [animationData, setAnimationData] =
    useState<LottieAnimationData | null>(null);

  useEffect(() => {
    fetch(staticFile(`assets/lottie/useanimations/${file}`))
      .then((res) => res.json())
      .then((json: LottieAnimationData) => {
        setAnimationData(json);
        continueRender(handle);
      })
      .catch((err) => {
        cancelRender(err);
      });
  }, [file, handle]);

  if (!animationData) {
    return null;
  }

  return (
    <div
      style={{
        width: size,
        height: size,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        filter:
          tintFilter ?? (invertForDark ? "brightness(0) invert(1)" : undefined),
      }}
    >
      <Lottie
        animationData={animationData}
        loop={loop}
        playbackRate={playbackRate}
        style={{width: size, height: size}}
      />
    </div>
  );
};
