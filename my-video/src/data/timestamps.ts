export type WordTimestamp = {
  readonly word: string;
  readonly start: number;
  readonly end: number;
};

export type BeatTiming = {
  readonly duration: number;
  readonly words: readonly WordTimestamp[];
};

export const TIMESTAMPS: Record<"beat1" | "beat2" | "beat3" | "beat4", BeatTiming> = {
  "beat1": {
    "duration": 18.111565,
    "words": [
      {
        "word": "Most",
        "start": 0.0,
        "end": 0.232
      },
      {
        "word": "startups",
        "start": 0.255,
        "end": 0.58
      },
      {
        "word": "don't",
        "start": 0.627,
        "end": 0.813
      },
      {
        "word": "die",
        "start": 0.859,
        "end": 1.057
      },
      {
        "word": "from",
        "start": 1.091,
        "end": 1.207
      },
      {
        "word": "bad",
        "start": 1.254,
        "end": 1.405
      },
      {
        "word": "product.",
        "start": 1.451,
        "end": 1.858
      },
      {
        "word": "They",
        "start": 2.252,
        "end": 2.415
      },
      {
        "word": "die",
        "start": 2.485,
        "end": 2.682
      },
      {
        "word": "because",
        "start": 2.728,
        "end": 2.984
      },
      {
        "word": "founders",
        "start": 3.053,
        "end": 3.46
      },
      {
        "word": "allocate",
        "start": 3.506,
        "end": 3.878
      },
      {
        "word": "capital",
        "start": 3.913,
        "end": 4.307
      },
      {
        "word": "blindly",
        "start": 4.377,
        "end": 4.737
      },
      {
        "word": "off",
        "start": 4.783,
        "end": 4.888
      },
      {
        "word": "a",
        "start": 4.934,
        "end": 4.957
      },
      {
        "word": "bank",
        "start": 5.004,
        "end": 5.178
      },
      {
        "word": "balance,",
        "start": 5.224,
        "end": 5.712
      },
      {
        "word": "with",
        "start": 5.898,
        "end": 6.084
      },
      {
        "word": "zero",
        "start": 6.13,
        "end": 6.513
      },
      {
        "word": "institutional",
        "start": 6.56,
        "end": 7.105
      },
      {
        "word": "memory.",
        "start": 7.152,
        "end": 7.558
      },
      {
        "word": "Look",
        "start": 8.093,
        "end": 8.255
      },
      {
        "word": "at",
        "start": 8.29,
        "end": 8.336
      },
      {
        "word": "the",
        "start": 8.36,
        "end": 8.429
      },
      {
        "word": "curve:",
        "start": 8.464,
        "end": 8.859
      },
      {
        "word": "ninety",
        "start": 9.358,
        "end": 9.602
      },
      {
        "word": "percent",
        "start": 9.648,
        "end": 9.892
      },
      {
        "word": "of",
        "start": 9.915,
        "end": 9.962
      },
      {
        "word": "startups",
        "start": 9.997,
        "end": 10.322
      },
      {
        "word": "fail.",
        "start": 10.356,
        "end": 10.693
      },
      {
        "word": "Half",
        "start": 11.03,
        "end": 11.239
      },
      {
        "word": "are",
        "start": 11.285,
        "end": 11.378
      },
      {
        "word": "gone",
        "start": 11.413,
        "end": 11.576
      },
      {
        "word": "by",
        "start": 11.61,
        "end": 11.692
      },
      {
        "word": "year",
        "start": 11.738,
        "end": 11.866
      },
      {
        "word": "five,",
        "start": 11.924,
        "end": 12.191
      },
      {
        "word": "seventy",
        "start": 12.632,
        "end": 12.934
      },
      {
        "word": "percent",
        "start": 12.98,
        "end": 13.271
      },
      {
        "word": "by",
        "start": 13.317,
        "end": 13.398
      },
      {
        "word": "year",
        "start": 13.445,
        "end": 13.584
      },
      {
        "word": "ten\u2014killed",
        "start": 13.642,
        "end": 14.548
      },
      {
        "word": "by",
        "start": 14.583,
        "end": 14.664
      },
      {
        "word": "premature",
        "start": 14.733,
        "end": 15.128
      },
      {
        "word": "hiring,",
        "start": 15.151,
        "end": 15.488
      },
      {
        "word": "cloud",
        "start": 15.627,
        "end": 15.953
      },
      {
        "word": "creep,",
        "start": 15.999,
        "end": 16.324
      },
      {
        "word": "and",
        "start": 16.37,
        "end": 16.51
      },
      {
        "word": "scaling",
        "start": 16.579,
        "end": 16.905
      },
      {
        "word": "ads",
        "start": 16.951,
        "end": 17.09
      },
      {
        "word": "before",
        "start": 17.125,
        "end": 17.334
      },
      {
        "word": "retention.",
        "start": 17.369,
        "end": 18.112
      }
    ]
  },
  "beat2": {
    "duration": 16.346848,
    "words": [
      {
        "word": "Standard",
        "start": 0.0,
        "end": 0.406
      },
      {
        "word": "AI",
        "start": 0.441,
        "end": 0.639
      },
      {
        "word": "tools",
        "start": 0.685,
        "end": 0.975
      },
      {
        "word": "fail",
        "start": 1.033,
        "end": 1.324
      },
      {
        "word": "because",
        "start": 1.382,
        "end": 1.637
      },
      {
        "word": "they're",
        "start": 1.683,
        "end": 1.916
      },
      {
        "word": "stateless.",
        "start": 1.962,
        "end": 2.659
      },
      {
        "word": "Upload",
        "start": 3.274,
        "end": 3.611
      },
      {
        "word": "a",
        "start": 3.657,
        "end": 3.68
      },
      {
        "word": "CSV",
        "start": 3.727,
        "end": 4.226
      },
      {
        "word": "today,",
        "start": 4.365,
        "end": 4.807
      },
      {
        "word": "get",
        "start": 4.946,
        "end": 5.097
      },
      {
        "word": "generic",
        "start": 5.143,
        "end": 5.503
      },
      {
        "word": "advice\u2014zero",
        "start": 5.55,
        "end": 6.85
      },
      {
        "word": "memory",
        "start": 6.92,
        "end": 7.221
      },
      {
        "word": "of",
        "start": 7.372,
        "end": 7.477
      },
      {
        "word": "making",
        "start": 7.535,
        "end": 7.755
      },
      {
        "word": "the",
        "start": 7.802,
        "end": 7.872
      },
      {
        "word": "same",
        "start": 7.93,
        "end": 8.197
      },
      {
        "word": "mistake",
        "start": 8.231,
        "end": 8.568
      },
      {
        "word": "six",
        "start": 8.615,
        "end": 8.777
      },
      {
        "word": "months",
        "start": 8.835,
        "end": 9.044
      },
      {
        "word": "ago.",
        "start": 9.067,
        "end": 9.404
      },
      {
        "word": "Founders",
        "start": 10.02,
        "end": 10.426
      },
      {
        "word": "shouldn't",
        "start": 10.461,
        "end": 10.763
      },
      {
        "word": "outsource",
        "start": 10.809,
        "end": 11.204
      },
      {
        "word": "judgment.",
        "start": 11.239,
        "end": 11.645
      },
      {
        "word": "Our",
        "start": 11.866,
        "end": 12.028
      },
      {
        "word": "agent",
        "start": 12.075,
        "end": 12.33
      },
      {
        "word": "isn't",
        "start": 12.376,
        "end": 12.562
      },
      {
        "word": "a",
        "start": 12.597,
        "end": 12.62
      },
      {
        "word": "proxy;",
        "start": 12.655,
        "end": 13.201
      },
      {
        "word": "it's",
        "start": 13.421,
        "end": 13.584
      },
      {
        "word": "a",
        "start": 13.619,
        "end": 13.654
      },
      {
        "word": "ruthless",
        "start": 13.712,
        "end": 14.095
      },
      {
        "word": "financial",
        "start": 14.141,
        "end": 14.524
      },
      {
        "word": "memory",
        "start": 14.571,
        "end": 14.849
      },
      {
        "word": "and",
        "start": 15.07,
        "end": 15.244
      },
      {
        "word": "simulation",
        "start": 15.291,
        "end": 15.732
      },
      {
        "word": "engine.",
        "start": 15.778,
        "end": 16.347
      }
    ]
  },
  "beat3": {
    "duration": 26.842268,
    "words": [
      {
        "word": "Using",
        "start": 0.0,
        "end": 0.267
      },
      {
        "word": "Hindsight's",
        "start": 0.313,
        "end": 0.755
      },
      {
        "word": "three",
        "start": 0.801,
        "end": 0.998
      },
      {
        "word": "memory",
        "start": 1.045,
        "end": 1.312
      },
      {
        "word": "layers,",
        "start": 1.358,
        "end": 1.707
      },
      {
        "word": "it",
        "start": 1.753,
        "end": 1.858
      },
      {
        "word": "turns",
        "start": 1.881,
        "end": 2.159
      },
      {
        "word": "Stripe,",
        "start": 2.31,
        "end": 2.81
      },
      {
        "word": "bank,",
        "start": 2.995,
        "end": 3.46
      },
      {
        "word": "cloud,",
        "start": 3.75,
        "end": 4.168
      },
      {
        "word": "and",
        "start": 4.226,
        "end": 4.342
      },
      {
        "word": "payroll",
        "start": 4.447,
        "end": 4.76
      },
      {
        "word": "logs",
        "start": 4.807,
        "end": 5.085
      },
      {
        "word": "into",
        "start": 5.329,
        "end": 5.515
      },
      {
        "word": "living",
        "start": 5.573,
        "end": 5.793
      },
      {
        "word": "memory.",
        "start": 5.828,
        "end": 6.258
      },
      {
        "word": "Facts",
        "start": 6.873,
        "end": 7.152
      },
      {
        "word": "flag",
        "start": 7.175,
        "end": 7.454
      },
      {
        "word": "silent",
        "start": 7.512,
        "end": 7.848
      },
      {
        "word": "creep\u2014idle",
        "start": 7.895,
        "end": 9.009
      },
      {
        "word": "GPUs,",
        "start": 9.056,
        "end": 9.903
      },
      {
        "word": "unused",
        "start": 10.043,
        "end": 10.449
      },
      {
        "word": "seats,",
        "start": 10.484,
        "end": 10.786
      },
      {
        "word": "vendor",
        "start": 10.821,
        "end": 11.064
      },
      {
        "word": "hikes.",
        "start": 11.111,
        "end": 11.529
      },
      {
        "word": "Experiences",
        "start": 12.144,
        "end": 12.655
      },
      {
        "word": "remember",
        "start": 12.701,
        "end": 13.026
      },
      {
        "word": "ROI:",
        "start": 13.073,
        "end": 13.665
      },
      {
        "word": "boosting",
        "start": 13.886,
        "end": 14.234
      },
      {
        "word": "Q1",
        "start": 14.28,
        "end": 14.663
      },
      {
        "word": "ad",
        "start": 14.733,
        "end": 14.896
      },
      {
        "word": "spend",
        "start": 14.942,
        "end": 15.174
      },
      {
        "word": "forty",
        "start": 15.244,
        "end": 15.476
      },
      {
        "word": "percent",
        "start": 15.534,
        "end": 15.836
      },
      {
        "word": "before",
        "start": 15.882,
        "end": 16.115
      },
      {
        "word": "fixing",
        "start": 16.161,
        "end": 16.417
      },
      {
        "word": "retention",
        "start": 16.463,
        "end": 16.904
      },
      {
        "word": "spiked",
        "start": 16.962,
        "end": 17.252
      },
      {
        "word": "CAC",
        "start": 17.334,
        "end": 17.659
      },
      {
        "word": "two",
        "start": 17.81,
        "end": 17.949
      },
      {
        "word": "point",
        "start": 18.007,
        "end": 18.193
      },
      {
        "word": "one",
        "start": 18.239,
        "end": 18.367
      },
      {
        "word": "X",
        "start": 18.39,
        "end": 18.53
      },
      {
        "word": "and",
        "start": 18.576,
        "end": 18.657
      },
      {
        "word": "shaved",
        "start": 18.704,
        "end": 19.064
      },
      {
        "word": "six",
        "start": 19.667,
        "end": 19.783
      },
      {
        "word": "weeks",
        "start": 19.841,
        "end": 20.062
      },
      {
        "word": "off",
        "start": 20.108,
        "end": 20.248
      },
      {
        "word": "runway.",
        "start": 20.294,
        "end": 20.735
      },
      {
        "word": "Reflection",
        "start": 21.351,
        "end": 21.78
      },
      {
        "word": "simulates",
        "start": 21.838,
        "end": 22.21
      },
      {
        "word": "two",
        "start": 22.256,
        "end": 22.442
      },
      {
        "word": "senior",
        "start": 22.5,
        "end": 22.79
      },
      {
        "word": "hires\u2014dropping",
        "start": 22.837,
        "end": 23.94
      },
      {
        "word": "cash-out",
        "start": 23.986,
        "end": 24.416
      },
      {
        "word": "from",
        "start": 24.462,
        "end": 24.636
      },
      {
        "word": "fourteen",
        "start": 25.182,
        "end": 25.519
      },
      {
        "word": "months",
        "start": 25.565,
        "end": 25.797
      },
      {
        "word": "to",
        "start": 25.844,
        "end": 25.913
      },
      {
        "word": "eight",
        "start": 26.018,
        "end": 26.204
      },
      {
        "word": "point",
        "start": 26.25,
        "end": 26.448
      },
      {
        "word": "five.",
        "start": 26.506,
        "end": 26.842
      }
    ]
  },
  "beat4": {
    "duration": 18.854603,
    "words": [
      {
        "word": "This",
        "start": 0.0,
        "end": 0.244
      },
      {
        "word": "hits",
        "start": 0.29,
        "end": 0.511
      },
      {
        "word": "every",
        "start": 0.627,
        "end": 0.871
      },
      {
        "word": "judging",
        "start": 0.952,
        "end": 1.242
      },
      {
        "word": "criterion:",
        "start": 1.289,
        "end": 2.032
      },
      {
        "word": "clear",
        "start": 2.566,
        "end": 2.81
      },
      {
        "word": "fifty-dollar-plus",
        "start": 2.868,
        "end": 3.611
      },
      {
        "word": "B2B",
        "start": 3.669,
        "end": 4.017
      },
      {
        "word": "willingness",
        "start": 4.122,
        "end": 4.563
      },
      {
        "word": "to",
        "start": 4.598,
        "end": 4.656
      },
      {
        "word": "pay,",
        "start": 4.702,
        "end": 5.108
      },
      {
        "word": "undeniable",
        "start": 5.642,
        "end": 6.2
      },
      {
        "word": "Day",
        "start": 6.246,
        "end": 6.409
      },
      {
        "word": "one",
        "start": 6.478,
        "end": 6.711
      },
      {
        "word": "versus",
        "start": 6.815,
        "end": 7.175
      },
      {
        "word": "Day",
        "start": 7.256,
        "end": 7.546
      },
      {
        "word": "thirty",
        "start": 7.697,
        "end": 7.953
      },
      {
        "word": "memory,",
        "start": 7.999,
        "end": 8.475
      },
      {
        "word": "and",
        "start": 8.812,
        "end": 8.963
      },
      {
        "word": "zero",
        "start": 9.067,
        "end": 9.439
      },
      {
        "word": "integration",
        "start": 9.497,
        "end": 9.973
      },
      {
        "word": "risk.",
        "start": 10.019,
        "end": 10.426
      },
      {
        "word": "We",
        "start": 11.145,
        "end": 11.262
      },
      {
        "word": "seed",
        "start": 11.308,
        "end": 11.505
      },
      {
        "word": "twelve",
        "start": 11.587,
        "end": 11.947
      },
      {
        "word": "months",
        "start": 11.993,
        "end": 12.26
      },
      {
        "word": "of",
        "start": 12.295,
        "end": 12.353
      },
      {
        "word": "realistic",
        "start": 12.411,
        "end": 12.771
      },
      {
        "word": "ledger",
        "start": 12.806,
        "end": 13.015
      },
      {
        "word": "data",
        "start": 13.061,
        "end": 13.235
      },
      {
        "word": "into",
        "start": 13.317,
        "end": 13.491
      },
      {
        "word": "Hindsight",
        "start": 13.56,
        "end": 13.99
      },
      {
        "word": "and",
        "start": 14.036,
        "end": 14.141
      },
      {
        "word": "ship",
        "start": 14.187,
        "end": 14.35
      },
      {
        "word": "a",
        "start": 14.396,
        "end": 14.419
      },
      {
        "word": "deterministic,",
        "start": 14.466,
        "end": 15.162
      },
      {
        "word": "visually",
        "start": 15.302,
        "end": 15.673
      },
      {
        "word": "killer",
        "start": 15.72,
        "end": 15.952
      },
      {
        "word": "demo.",
        "start": 15.998,
        "end": 16.335
      },
      {
        "word": "Let's",
        "start": 16.788,
        "end": 16.985
      },
      {
        "word": "build",
        "start": 17.02,
        "end": 17.194
      },
      {
        "word": "the",
        "start": 17.229,
        "end": 17.299
      },
      {
        "word": "Startup",
        "start": 17.345,
        "end": 17.647
      },
      {
        "word": "Financial",
        "start": 17.705,
        "end": 18.042
      },
      {
        "word": "Ops",
        "start": 18.088,
        "end": 18.228
      },
      {
        "word": "Agent.",
        "start": 18.262,
        "end": 18.854
      }
    ]
  }
} as const;

export const getWordStartSec = (
  beat: keyof typeof TIMESTAMPS,
  query: string,
  occurrence = 0,
): number => {
  const normalized = query.toLowerCase();
  let count = 0;
  for (const w of TIMESTAMPS[beat].words) {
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
