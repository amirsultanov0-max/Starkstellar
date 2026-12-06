import { DurableObject } from 'cloudflare:workers';

const PORT = 8765;
const IDLE_TIMEOUT_MS = 16 * 60_000;
const encoder = new TextEncoder();

async function equalCredentials(supplied, expected) {
  const [actual, wanted] = await Promise.all([supplied, expected].map(async value => (
    new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(value)))
  )));
  return actual.reduce((difference, byte, index) => difference | (byte ^ wanted[index]), 0) === 0;
}

export class StarkstellarContainer extends DurableObject {
  starting;

  async fetch(request) {
    this.starting ??= this.start().finally(() => { this.starting = undefined; });
    await this.starting;

    const url = new URL(request.url);
    url.protocol = 'http:';
    url.host = 'container';
    const forwarded = new Request(url, request);
    forwarded.headers.delete('host');
    forwarded.headers.delete('authorization');
    return this.ctx.container.getTcpPort(PORT).fetch(forwarded);
  }

  async start() {
    const container = this.ctx.container;
    if (!container.running) {
      container.start({
        image: container.images.base,
        instance: 'standard-1',
        enableInternet: true,
        env: {
          SUPABASE_URL: this.env.SUPABASE_URL,
          SUPABASE_SECRET_KEY: this.env.SUPABASE_SECRET_KEY,
          STARKSTELLAR_ORIGIN: this.env.STARKSTELLAR_ORIGIN,
        },
      });
    }
    await container.setInactivityTimeout(IDLE_TIMEOUT_MS);

    const port = container.getTcpPort(PORT);
    for (let attempt = 0; attempt < 60; attempt += 1) {
      try {
        const response = await port.fetch('http://container/health', { signal: AbortSignal.timeout(1000) });
        await response.body?.cancel();
        if (response.ok) return;
      } catch {
        // The container may still be starting.
      }
      await scheduler.wait(300);
    }
    throw new Error('Starkstellar container did not become ready');
  }
}

export default {
  async fetch(request, env) {
    const origin = new URL(request.url).origin;
    const headers = { 'Cache-Control': 'no-store' };
    if (!env.STARKSTELLAR_PREVIEW_PASSWORD || !env.SUPABASE_URL || !env.SUPABASE_SECRET_KEY ||
        env.STARKSTELLAR_ORIGIN !== origin) {
      return new Response('Starkstellar preview is being configured.', { status: 503, headers });
    }
    const expected = `Basic ${btoa(`starkstellar:${env.STARKSTELLAR_PREVIEW_PASSWORD}`)}`;
    if (!await equalCredentials(request.headers.get('Authorization') ?? '', expected)) {
      headers['WWW-Authenticate'] = 'Basic realm="Starkstellar preview"';
      return new Response('Preview sign-in required.', { status: 401, headers });
    }
    if (request.method === 'POST' && request.headers.get('Origin') !== origin) {
      return new Response('Submit changes from the Starkstellar dashboard.', { status: 403, headers });
    }
    try {
      const upstream = await env.STARKSTELLAR.getByName('preview').fetch(request);
      const response = new Response(upstream.body, upstream);
      response.headers.set('Cache-Control', 'private, no-store');
      return response;
    } catch {
      return new Response('Starkstellar is starting or unavailable. Try again shortly.', { status: 503, headers });
    }
  },
};
