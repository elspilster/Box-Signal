const key = 'boxsignal:production:fun-pack-01:downloads-started';
const zip = '/fun-pack/Box-Signal-Fun-Pack-01.zip';

async function requestCount(command) {
  const { UPSTASH_REDIS_REST_URL, UPSTASH_REDIS_REST_TOKEN } = process.env;
  if (!UPSTASH_REDIS_REST_URL || !UPSTASH_REDIS_REST_TOKEN) {
    throw new Error('Download counter storage is missing');
  }
  const response = await fetch(UPSTASH_REDIS_REST_URL, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${UPSTASH_REDIS_REST_TOKEN}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify([command, key]),
    signal: AbortSignal.timeout(2000),
  });
  if (!response.ok) throw new Error('Download counter storage request failed');
  const { result, error } = await response.json();
  const count = Number(result);
  if (error || result === undefined || !Number.isSafeInteger(count) || count < 0) {
    throw new Error('Download counter storage returned an invalid count');
  }
  return count;
}

module.exports = async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method === 'GET') {
    try {
      return res.status(200).json({ count: await requestCount('GET') });
    } catch {
      return res.status(503).json({ error: 'Download count unavailable' });
    }
  }

  if (req.method === 'POST') {
    if (req.headers['sec-fetch-site'] === 'cross-site') {
      return res.status(403).end();
    }
    if (process.env.VERCEL_ENV === 'production') {
      try {
        await requestCount('INCR');
      } catch {
        console.warn('Fun Pack download counter increment failed');
      }
    }
    res.setHeader('Location', zip);
    return res.status(303).end();
  }
  res.setHeader('Allow', 'GET, POST');
  return res.status(405).end();
};
