type HistoryPoint = { year: number; papers: number; release_share: number };
type Topic = { field: string; papers: number; history: HistoryPoint[] };
type Request = { topics: Topic[] };
self.onmessage = (event: MessageEvent<Request>) => {
  const fields = new Map<string, number>();
  const yearly = new Map<number, number>();
  for (const topic of event.data.topics) {
    fields.set(topic.field, (fields.get(topic.field) ?? 0) + topic.papers);
    for (const item of topic.history)
      yearly.set(item.year, (yearly.get(item.year) ?? 0) + item.papers);
  }
  self.postMessage({
    fields: [...fields]
      .map(([name, papers]) => ({ name, papers }))
      .sort((a, b) => b.papers - a.papers),
    yearly: [...yearly]
      .map(([year, papers]) => ({ year, papers }))
      .sort((a, b) => a.year - b.year),
  });
};
export {};
