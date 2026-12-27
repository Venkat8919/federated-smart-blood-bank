import { describe, it, expect, vi } from 'vitest';
import { extractApiError, unwrapList, apiRequest } from '../api/client';

describe('API Client Error Handling & Normalization', () => {
  it('extracts DRF error, detail, non_field_errors, field maps, strings, and network failures', () => {
    expect(extractApiError({ response: { data: { error: 'Unit expired.' } } })).toBe('Unit expired.');
    expect(extractApiError({ response: { data: { detail: 'Token expired.' } } })).toBe('Token expired.');
    expect(
      extractApiError({ response: { data: { non_field_errors: ['Invalid login.', 'Retry later.'] } } })
    ).toBe('Invalid login. Retry later.');
    expect(
      extractApiError({ response: { data: { status: 400, email: ['Already used.'], age: 'Too low' } } })
    ).toBe('email: Already used. | age: Too low');
    expect(extractApiError({ response: { data: 'Plain server failure' } })).toBe('Plain server failure');
    expect(extractApiError({ code: 'ERR_NETWORK' })).toContain('Unable to reach the backend API server');
    expect(extractApiError({ response: { status: 500, data: null } }, 'Custom fallback')).toBe('Custom fallback');
  });

  it('normalizes array and paginated DRF list responses cleanly', () => {
    expect(unwrapList([{ id: 1 }])).toEqual([{ id: 1 }]);
    expect(unwrapList({ results: [{ id: 2 }] })).toEqual([{ id: 2 }]);
    expect(unwrapList({ unexpected: true })).toEqual([]);
    expect(unwrapList(null)).toEqual([]);
  });

  it('apiRequest returns response.data on success and throws enriched Error with status on failure', async () => {
    const ok = await apiRequest(async () => ({ data: { status: 'online' } }), 'fallback');
    expect(ok).toEqual({ status: 'online' });

    const failure = { response: { status: 403, data: { detail: 'Forbidden action.' } } };
    await expect(
      apiRequest(vi.fn().mockRejectedValue(failure), 'fallback')
    ).rejects.toMatchObject({
      message: 'Forbidden action.',
      status: 403,
      response: failure.response,
    });
  });
});
