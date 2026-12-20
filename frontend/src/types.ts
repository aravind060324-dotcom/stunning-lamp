export type Theme = {
  id: string;
  label: string;
  signal: number;
  review_count?: number;
};

export type Quote = {
  text: string;
  review_id: string;
  theme_id: string;
};

export type Action = {
  text: string;
  theme_id: string;
};

export type Pulse = {
  week_of: string;
  product: string;
  top_themes: Theme[];
  quotes: Quote[];
  actions: Action[];
  doc_url: string | null;
};

export type PulsePayload = {
  generated_at: string;
  meta: {
    word_count?: number;
    max_words?: number;
  };
  pulse: Pulse;
};
