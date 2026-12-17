export type CutWordTimestamp = {
  readonly word: string;
  readonly start: number;
  readonly end: number;
};

export type CutTiming = {
  readonly duration: number;
  readonly words: readonly CutWordTimestamp[];
};

export type CutId =
  | "cut1"
  | "cut2"
  | "cut3"
  | "cut4"
  | "cut5"
  | "cut6"
  | "cut7"
  | "cut8"
  | "cut9";

export const CUT_TIMESTAMPS: Record<CutId, CutTiming> = {
  "cut1": {
    "duration": 5.479909,
    "words": [
      {
        "word": "Solo",
        "start": 0.0,
        "end": 0.279
      },
      {
        "word": "founders",
        "start": 0.325,
        "end": 0.604
      },
      {
        "word": "don't",
        "start": 0.639,
        "end": 0.801
      },
      {
        "word": "fail",
        "start": 0.836,
        "end": 0.975
      },
      {
        "word": "from",
        "start": 1.01,
        "end": 1.126
      },
      {
        "word": "bad",
        "start": 1.161,
        "end": 1.312
      },
      {
        "word": "code.",
        "start": 1.358,
        "end": 1.695
      },
      {
        "word": "They",
        "start": 2.078,
        "end": 2.218
      },
      {
        "word": "burn",
        "start": 2.252,
        "end": 2.403
      },
      {
        "word": "out",
        "start": 2.438,
        "end": 2.543
      },
      {
        "word": "making",
        "start": 2.577,
        "end": 2.775
      },
      {
        "word": "high-stakes",
        "start": 2.844,
        "end": 3.297
      },
      {
        "word": "money",
        "start": 3.355,
        "end": 3.553
      },
      {
        "word": "and",
        "start": 3.762,
        "end": 3.924
      },
      {
        "word": "product",
        "start": 3.994,
        "end": 4.296
      },
      {
        "word": "calls",
        "start": 4.319,
        "end": 4.505
      },
      {
        "word": "alone",
        "start": 4.54,
        "end": 4.737
      },
      {
        "word": "at",
        "start": 4.76,
        "end": 4.818
      },
      {
        "word": "midnight.",
        "start": 4.853,
        "end": 5.48
      }
    ]
  },
  "cut2": {
    "duration": 7.383946,
    "words": [
      {
        "word": "Big",
        "start": 0.0,
        "end": 0.221
      },
      {
        "word": "companies",
        "start": 0.244,
        "end": 0.534
      },
      {
        "word": "build",
        "start": 0.569,
        "end": 0.731
      },
      {
        "word": "custom",
        "start": 0.789,
        "end": 1.091
      },
      {
        "word": "finance",
        "start": 1.196,
        "end": 1.591
      },
      {
        "word": "software.",
        "start": 1.614,
        "end": 2.125
      },
      {
        "word": "Small",
        "start": 2.508,
        "end": 2.717
      },
      {
        "word": "builders",
        "start": 2.752,
        "end": 3.03
      },
      {
        "word": "don't",
        "start": 3.065,
        "end": 3.216
      },
      {
        "word": "want",
        "start": 3.239,
        "end": 3.367
      },
      {
        "word": "bloated",
        "start": 3.425,
        "end": 3.727
      },
      {
        "word": "dashboards\u2014and",
        "start": 3.773,
        "end": 4.876
      },
      {
        "word": "stateless",
        "start": 4.934,
        "end": 5.283
      },
      {
        "word": "AI",
        "start": 5.329,
        "end": 5.619
      },
      {
        "word": "forgets",
        "start": 5.666,
        "end": 5.944
      },
      {
        "word": "mistakes",
        "start": 6.002,
        "end": 6.339
      },
      {
        "word": "from",
        "start": 6.374,
        "end": 6.513
      },
      {
        "word": "six",
        "start": 6.571,
        "end": 6.711
      },
      {
        "word": "months",
        "start": 6.757,
        "end": 6.943
      },
      {
        "word": "ago.",
        "start": 6.978,
        "end": 7.384
      }
    ]
  },
  "cut3": {
    "duration": 7.012426,
    "words": [
      {
        "word": "Meet",
        "start": 0.0,
        "end": 0.244
      },
      {
        "word": "Kairo,",
        "start": 0.302,
        "end": 0.766
      },
      {
        "word": "your",
        "start": 0.952,
        "end": 1.091
      },
      {
        "word": "Cognitive",
        "start": 1.126,
        "end": 1.463
      },
      {
        "word": "Ops",
        "start": 1.498,
        "end": 1.683
      },
      {
        "word": "Agent\u2014a",
        "start": 1.718,
        "end": 2.496
      },
      {
        "word": "zero-complexity",
        "start": 2.601,
        "end": 3.367
      },
      {
        "word": "taste",
        "start": 3.425,
        "end": 3.68
      },
      {
        "word": "of",
        "start": 3.715,
        "end": 3.773
      },
      {
        "word": "real",
        "start": 3.878,
        "end": 4.029
      },
      {
        "word": "decision",
        "start": 4.075,
        "end": 4.389
      },
      {
        "word": "tech",
        "start": 4.447,
        "end": 4.656
      },
      {
        "word": "powered",
        "start": 4.992,
        "end": 5.259
      },
      {
        "word": "by",
        "start": 5.283,
        "end": 5.375
      },
      {
        "word": "Hindsight",
        "start": 5.445,
        "end": 5.909
      },
      {
        "word": "and",
        "start": 5.944,
        "end": 6.049
      },
      {
        "word": "Band",
        "start": 6.107,
        "end": 6.327
      },
      {
        "word": "AI.",
        "start": 6.374,
        "end": 7.012
      }
    ]
  },
  "cut4": {
    "duration": 8.823583,
    "words": [
      {
        "word": "Watch",
        "start": 0.0,
        "end": 0.267
      },
      {
        "word": "the",
        "start": 0.313,
        "end": 0.383
      },
      {
        "word": "learning",
        "start": 0.418,
        "end": 0.65
      },
      {
        "word": "curve.",
        "start": 0.685,
        "end": 0.998
      },
      {
        "word": "At",
        "start": 1.335,
        "end": 1.474
      },
      {
        "word": "interaction",
        "start": 1.533,
        "end": 1.974
      },
      {
        "word": "one,",
        "start": 2.055,
        "end": 2.322
      },
      {
        "word": "generic",
        "start": 2.508,
        "end": 2.833
      },
      {
        "word": "AI",
        "start": 2.961,
        "end": 3.03
      },
      {
        "word": "says:",
        "start": 3.088,
        "end": 3.471
      },
      {
        "word": "sure,",
        "start": 3.808,
        "end": 4.18
      },
      {
        "word": "spend",
        "start": 4.331,
        "end": 4.516
      },
      {
        "word": "fifteen",
        "start": 4.551,
        "end": 4.818
      },
      {
        "word": "hundred",
        "start": 4.853,
        "end": 5.074
      },
      {
        "word": "on",
        "start": 5.108,
        "end": 5.178
      },
      {
        "word": "ads.",
        "start": 5.236,
        "end": 5.654
      },
      {
        "word": "By",
        "start": 5.991,
        "end": 6.13
      },
      {
        "word": "interaction",
        "start": 6.177,
        "end": 6.571
      },
      {
        "word": "twenty,",
        "start": 6.618,
        "end": 6.885
      },
      {
        "word": "Kairo",
        "start": 6.931,
        "end": 7.291
      },
      {
        "word": "remembers",
        "start": 7.338,
        "end": 7.674
      },
      {
        "word": "your",
        "start": 7.709,
        "end": 7.825
      },
      {
        "word": "Q1",
        "start": 7.86,
        "end": 8.173
      },
      {
        "word": "trap.",
        "start": 8.231,
        "end": 8.824
      }
    ]
  },
  "cut5": {
    "duration": 10.588299,
    "words": [
      {
        "word": "Summon",
        "start": 0.0,
        "end": 0.279
      },
      {
        "word": "the",
        "start": 0.348,
        "end": 0.418
      },
      {
        "word": "Council",
        "start": 0.464,
        "end": 0.778
      },
      {
        "word": "of",
        "start": 0.824,
        "end": 0.871
      },
      {
        "word": "Minds.",
        "start": 0.94,
        "end": 1.486
      },
      {
        "word": "The",
        "start": 1.869,
        "end": 1.962
      },
      {
        "word": "Strategist",
        "start": 2.009,
        "end": 2.496
      },
      {
        "word": "flags",
        "start": 2.554,
        "end": 2.81
      },
      {
        "word": "a",
        "start": 2.844,
        "end": 2.868
      },
      {
        "word": "leaky",
        "start": 2.937,
        "end": 3.181
      },
      {
        "word": "funnel.",
        "start": 3.251,
        "end": 3.646
      },
      {
        "word": "The",
        "start": 4.029,
        "end": 4.133
      },
      {
        "word": "Devil's",
        "start": 4.191,
        "end": 4.47
      },
      {
        "word": "Advocate",
        "start": 4.516,
        "end": 4.957
      },
      {
        "word": "recalls",
        "start": 5.143,
        "end": 5.433
      },
      {
        "word": "CAC",
        "start": 5.503,
        "end": 5.863
      },
      {
        "word": "doubling",
        "start": 5.991,
        "end": 6.316
      },
      {
        "word": "in",
        "start": 6.351,
        "end": 6.409
      },
      {
        "word": "fourteen",
        "start": 6.467,
        "end": 6.769
      },
      {
        "word": "days.",
        "start": 6.803,
        "end": 7.221
      },
      {
        "word": "And",
        "start": 7.558,
        "end": 7.686
      },
      {
        "word": "your",
        "start": 7.732,
        "end": 7.86
      },
      {
        "word": "Values",
        "start": 7.895,
        "end": 8.197
      },
      {
        "word": "Anchor",
        "start": 8.231,
        "end": 8.499
      },
      {
        "word": "protects",
        "start": 8.707,
        "end": 9.079
      },
      {
        "word": "twelve",
        "start": 9.149,
        "end": 9.451
      },
      {
        "word": "months",
        "start": 9.485,
        "end": 9.694
      },
      {
        "word": "of",
        "start": 9.729,
        "end": 9.799
      },
      {
        "word": "runway.",
        "start": 9.903,
        "end": 10.588
      }
    ]
  },
  "cut6": {
    "duration": 8.684263,
    "words": [
      {
        "word": "Under",
        "start": 0.0,
        "end": 0.209
      },
      {
        "word": "the",
        "start": 0.244,
        "end": 0.313
      },
      {
        "word": "hood,",
        "start": 0.337,
        "end": 0.557
      },
      {
        "word": "Hindsight",
        "start": 0.592,
        "end": 0.952
      },
      {
        "word": "connects",
        "start": 0.987,
        "end": 1.242
      },
      {
        "word": "Stripe,",
        "start": 1.277,
        "end": 1.66
      },
      {
        "word": "Linear,",
        "start": 1.869,
        "end": 2.194
      },
      {
        "word": "and",
        "start": 2.229,
        "end": 2.334
      },
      {
        "word": "cloud",
        "start": 2.368,
        "end": 2.589
      },
      {
        "word": "logs",
        "start": 2.624,
        "end": 2.856
      },
      {
        "word": "into",
        "start": 2.891,
        "end": 3.019
      },
      {
        "word": "Facts,",
        "start": 3.088,
        "end": 3.483
      },
      {
        "word": "Experiences,",
        "start": 3.553,
        "end": 4.11
      },
      {
        "word": "and",
        "start": 4.133,
        "end": 4.203
      },
      {
        "word": "Reflection\u2014automatically",
        "start": 4.249,
        "end": 5.7
      },
      {
        "word": "catching",
        "start": 5.747,
        "end": 6.026
      },
      {
        "word": "idle",
        "start": 6.107,
        "end": 6.339
      },
      {
        "word": "GPUs",
        "start": 6.374,
        "end": 6.908
      },
      {
        "word": "and",
        "start": 6.954,
        "end": 7.047
      },
      {
        "word": "unused",
        "start": 7.152,
        "end": 7.523
      },
      {
        "word": "seats",
        "start": 7.558,
        "end": 7.767
      },
      {
        "word": "before",
        "start": 7.802,
        "end": 7.988
      },
      {
        "word": "you",
        "start": 8.022,
        "end": 8.092
      },
      {
        "word": "pay.",
        "start": 8.139,
        "end": 8.684
      }
    ]
  },
  "cut7": {
    "duration": 5.10839,
    "words": [
      {
        "word": "Instead",
        "start": 0.0,
        "end": 0.313
      },
      {
        "word": "of",
        "start": 0.348,
        "end": 0.406
      },
      {
        "word": "crashing",
        "start": 0.464,
        "end": 0.882
      },
      {
        "word": "at",
        "start": 0.917,
        "end": 0.964
      },
      {
        "word": "eight",
        "start": 0.998,
        "end": 1.126
      },
      {
        "word": "point",
        "start": 1.149,
        "end": 1.312
      },
      {
        "word": "five",
        "start": 1.347,
        "end": 1.521
      },
      {
        "word": "months,",
        "start": 1.544,
        "end": 1.939
      },
      {
        "word": "Kairo",
        "start": 2.218,
        "end": 2.485
      },
      {
        "word": "blocks",
        "start": 2.519,
        "end": 2.786
      },
      {
        "word": "the",
        "start": 2.821,
        "end": 2.891
      },
      {
        "word": "burn",
        "start": 2.926,
        "end": 3.077
      },
      {
        "word": "spike",
        "start": 3.111,
        "end": 3.332
      },
      {
        "word": "and",
        "start": 3.367,
        "end": 3.471
      },
      {
        "word": "rescues",
        "start": 3.529,
        "end": 3.831
      },
      {
        "word": "your",
        "start": 3.855,
        "end": 3.982
      },
      {
        "word": "runway",
        "start": 4.017,
        "end": 4.249
      },
      {
        "word": "to",
        "start": 4.284,
        "end": 4.331
      },
      {
        "word": "thirteen.",
        "start": 4.365,
        "end": 5.108
      }
    ]
  },
  "cut8": {
    "duration": 8.405624,
    "words": [
      {
        "word": "Zero",
        "start": 0.0,
        "end": 0.313
      },
      {
        "word": "OAuth",
        "start": 0.395,
        "end": 0.685
      },
      {
        "word": "fragility,",
        "start": 0.72,
        "end": 1.289
      },
      {
        "word": "realistic",
        "start": 1.625,
        "end": 1.974
      },
      {
        "word": "twelve-month",
        "start": 2.009,
        "end": 2.38
      },
      {
        "word": "synthetic",
        "start": 2.415,
        "end": 2.705
      },
      {
        "word": "data,",
        "start": 2.74,
        "end": 3.1
      },
      {
        "word": "and",
        "start": 3.379,
        "end": 3.506
      },
      {
        "word": "built",
        "start": 3.576,
        "end": 3.762
      },
      {
        "word": "for",
        "start": 3.796,
        "end": 3.889
      },
      {
        "word": "every",
        "start": 3.924,
        "end": 4.087
      },
      {
        "word": "judging",
        "start": 4.133,
        "end": 4.365
      },
      {
        "word": "weight\u2014innovation,",
        "start": 4.4,
        "end": 5.422
      },
      {
        "word": "Hindsight",
        "start": 5.503,
        "end": 5.979
      },
      {
        "word": "memory,",
        "start": 6.014,
        "end": 6.351
      },
      {
        "word": "tech,",
        "start": 6.409,
        "end": 6.792
      },
      {
        "word": "UX,",
        "start": 6.85,
        "end": 7.372
      },
      {
        "word": "and",
        "start": 7.396,
        "end": 7.523
      },
      {
        "word": "real",
        "start": 7.57,
        "end": 7.721
      },
      {
        "word": "impact.",
        "start": 7.755,
        "end": 8.406
      }
    ]
  },
  "cut9": {
    "duration": 2.832834,
    "words": [
      {
        "word": "Council",
        "start": 0.0,
        "end": 0.29
      },
      {
        "word": "of",
        "start": 0.325,
        "end": 0.383
      },
      {
        "word": "Minds:",
        "start": 0.418,
        "end": 0.685
      },
      {
        "word": "Financial",
        "start": 0.72,
        "end": 1.033
      },
      {
        "word": "Ops",
        "start": 1.08,
        "end": 1.231
      },
      {
        "word": "Agent.",
        "start": 1.265,
        "end": 1.556
      },
      {
        "word": "Let's",
        "start": 1.765,
        "end": 1.939
      },
      {
        "word": "build",
        "start": 1.974,
        "end": 2.136
      },
      {
        "word": "and",
        "start": 2.171,
        "end": 2.252
      },
      {
        "word": "ship.",
        "start": 2.299,
        "end": 2.833
      }
    ]
  }
} as const;

export const getCutWordStartSec = (
  cut: CutId,
  query: string,
  occurrence = 0,
): number => {
  const normalized = query.toLowerCase();
  let count = 0;
  for (const w of CUT_TIMESTAMPS[cut].words) {
    const clean = w.word.toLowerCase().replace(/[^a-z0-9-]/g, "");
    if (clean.includes(normalized)) {
      if (count === occurrence) {
        return w.start;
      }
      count += 1;
    }
  }
  return 0;
};
