import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [{ duration: '30s', target: 10 }, { duration: '2m', target: 10 }, { duration: '20s', target: 0 }],
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<750'], checks: ['rate>0.99'] },
};

export default function () {
  const response = http.get('https://shop-dev.lab.local/items');
  check(response, { 'items available': r => r.status === 200 && Array.isArray(r.json()) });
  sleep(0.2);
}
