import http from 'k6/http';
import { check } from 'k6';
import { Rate } from 'k6/metrics';

const errors = new Rate('application_errors');
const scenario = __ENV.CASE || 'health';
const base = __ENV.BASE_URL || 'http://php:8000';
const limit = Number(__ENV.CPU_LIMIT || 50000);
const payload = JSON.stringify({ title: 'Publicação de benchmark', body: 'Conteúdo determinístico usado pelas duas APIs.' });
if (!['health', 'list', 'show', 'create', 'cpu'].includes(scenario)) throw new Error('Cenário inválido');
if (!Number.isInteger(limit) || limit < 1 || limit > 100000) throw new Error('CPU_LIMIT inválido');

export const options = {
    scenarios: {
        measured: {
            executor: 'constant-vus',
            vus: Number(__ENV.VUS || 1),
            duration: __ENV.DURATION || '30s',
            gracefulStop: '5s',
        },
    },
    summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'min', 'max'],
    thresholds: { application_errors: ['rate==0'], http_req_failed: ['rate==0'], checks: ['rate==1'] },
    discardResponseBodies: false,
};

function primes(n) {
    let count = 0, checksum = 0;
    for (let candidate = 2; candidate <= n; candidate++) {
        let prime = true;
        for (let divisor = 2; divisor * divisor <= candidate; divisor++) {
            if (candidate % divisor === 0) { prime = false; break; }
        }
        if (prime) { count++; checksum += candidate; }
    }
    return { count, checksum };
}
const expected = scenario === 'cpu' ? primes(limit) : null;

export default function () {
    const params = { headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, timeout: '30s',
        tags: { name: scenario } };
    const path = { health: '/health', list: '/posts?page=1&per_page=20', show: '/posts/5000',
        create: '/posts', cpu: '/cpu?limit=' + limit }[scenario];
    const response = scenario === 'create' ? http.post(base + path, payload, params) : http.get(base + path, params);
    let valid = response.status === (scenario === 'create' ? 201 : 200);
    try {
        const body = response.json();
        if (scenario === 'health') valid = valid && body.status === 'ok';
        if (scenario === 'list') valid = valid && body.meta.total === 10000 && body.meta.page === 1 &&
            body.meta.per_page === 20 && body.data.length === 20 &&
            body.data.every((post, i) => post.id === i + 1 && post.title === 'Post ' + (i + 1) &&
                post.body === 'Conteúdo inicial da publicação ' + (i + 1) + '.');
        if (scenario === 'show') valid = valid && body.data.id === 5000 && body.data.title === 'Post 5000' &&
            body.data.body === 'Conteúdo inicial da publicação 5000.';
        if (scenario === 'create') valid = valid && Number.isSafeInteger(body.data.id) && body.data.id > 10000 &&
            body.data.title === JSON.parse(payload).title && body.data.body === JSON.parse(payload).body;
        if (scenario === 'cpu') valid = valid && body.limit === limit &&
            body.count === expected.count && body.checksum === expected.checksum;
    } catch (_) { valid = false; }
    check(response, { 'status e conteúdo corretos': () => valid });
    errors.add(!valid);
}

export function handleSummary(data) {
    return { [__ENV.SUMMARY || '/benchmarks/results/summary.json']: JSON.stringify(data, null, 2) };
}
