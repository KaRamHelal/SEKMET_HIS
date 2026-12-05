import { fhirBaseUrl, openmrsFetch } from '@openmrs/esm-framework';
import { type OrderAvailabilityHint, type OrderPriceHint } from '../types/order';

export const PRICE_HINT_FRESHNESS_MS = 5 * 60 * 1000;
export const AVAILABILITY_HINT_FRESHNESS_MS = 30 * 1000;

const MAX_CONCURRENT_SEARCHES = 4;
const RATE_LIMIT_BURST = 10;
const RATE_LIMIT_REFILL_PER_MS = 60 / 60_000;
const MAX_CACHED_CONTEXTS = 100;
const CLIENT_TIMEOUT_MS = 10_000;
const ORDER_HINT_CONTEXT_URL = 'https://sekmet-his.org/fhir/StructureDefinition/order-hint-context';
const OPENMRS_INVENTORY_ITEM_SYSTEM = 'http://fhir.openmrs.org/concept-system/inventory-item';
const SRX_OPERATION_OUTCOME_SYSTEM = 'https://sekmet-his.org/fhir/CodeSystem/operation-outcome';
const CANONICAL_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface PriceHintRequest {
  kind: 'price';
  orderableUuid: string;
  patientUuid: string;
  locationUuid: string;
}

export interface AvailabilityHintRequest {
  kind: 'availability';
  orderableUuid: string;
  patientUuid: string;
  locationUuid: string;
}

export type OrderHintRequest = PriceHintRequest | AvailabilityHintRequest;

export type OrderHintSearchResult =
  | { status: 'ready'; hint: OrderPriceHint | OrderAvailabilityHint; expiresAt: number }
  | { status: 'not-applicable'; expiresAt: number }
  | { status: 'unavailable' };

type SearchListener = (result: OrderHintSearchResult) => void;

interface CachedSearch {
  result: Exclude<OrderHintSearchResult, { status: 'unavailable' }>;
}

interface PendingSearch {
  key: string;
  request: OrderHintRequest;
  listeners: Set<SearchListener>;
  controller: AbortController;
  cancelled: boolean;
}

const cache = new Map<string, CachedSearch>();
const pendingByKey = new Map<string, PendingSearch>();
const queue: Array<PendingSearch> = [];

let activeSearches = 0;
let availableTokens = RATE_LIMIT_BURST;
let lastTokenRefill = Date.now();
let schedulerTimer: ReturnType<typeof setTimeout> | null = null;

export function getOrderHintRequestKey(request: OrderHintRequest): string {
  return JSON.stringify([request.kind, request.patientUuid, request.orderableUuid, request.locationUuid]);
}

export function isCanonicalOrderHintUuid(value: string): boolean {
  return CANONICAL_UUID.test(value);
}

// An orderable is an OpenMRS concept or drug UUID; CIEL concepts use the 36-character form 785AAAA... (HIS-0020 D237)
const ORDERABLE_UUID = /^[0-9A-Fa-f-]{36}$/;

export function isOrderableUuid(value: string): boolean {
  return ORDERABLE_UUID.test(value);
}

export function subscribeToOrderHint(
  request: OrderHintRequest,
  listener: SearchListener,
): () => void {
  const key = getOrderHintRequestKey(request);
  const cached = cache.get(key);
  if (cached) {
    if (cached.result.expiresAt > Date.now()) {
      listener(cached.result);
      return () => undefined;
    }
    cache.delete(key);
  }

  let pending = pendingByKey.get(key);
  if (!pending || pending.cancelled) {
    pending = {
      key,
      request,
      listeners: new Set(),
      controller: new AbortController(),
      cancelled: false,
    };
    pending.listeners.add(listener);
    pendingByKey.set(key, pending);
    queue.push(pending);
    scheduleQueue();
  } else {
    pending.listeners.add(listener);
  }

  return () => {
    pending?.listeners.delete(listener);
    if (pending && pending.listeners.size === 0) {
      pending.cancelled = true;
      pending.controller.abort();
      if (pendingByKey.get(key) === pending) {
        pendingByKey.delete(key);
      }
      scheduleQueue();
    }
  };
}

export function isOrderHintCacheFresh(request: OrderHintRequest): boolean {
  const key = getOrderHintRequestKey(request);
  const cached = cache.get(key);
  if (!cached) {
    return false;
  }
  if (cached.result.expiresAt <= Date.now()) {
    cache.delete(key);
    return false;
  }
  return true;
}

export function isOrderHintRequestPending(request: OrderHintRequest): boolean {
  const pending = pendingByKey.get(getOrderHintRequestKey(request));
  return Boolean(pending && !pending.cancelled);
}

export function invalidateOrderHintCache(request: OrderHintRequest): void {
  cache.delete(getOrderHintRequestKey(request));
}

function refillTokens(): void {
  const now = Date.now();
  const elapsed = Math.max(0, now - lastTokenRefill);
  availableTokens = Math.min(RATE_LIMIT_BURST, availableTokens + elapsed * RATE_LIMIT_REFILL_PER_MS);
  lastTokenRefill = now;
}

function scheduleQueue(): void {
  if (schedulerTimer) {
    clearTimeout(schedulerTimer);
    schedulerTimer = null;
  }

  refillTokens();
  while (activeSearches < MAX_CONCURRENT_SEARCHES && queue.length > 0) {
    const pending = queue.shift();
    if (!pending || pending.cancelled || pending.listeners.size === 0) {
      continue;
    }
    if (availableTokens < 1) {
      queue.unshift(pending);
      const delay = Math.max(1, Math.ceil((1 - availableTokens) / RATE_LIMIT_REFILL_PER_MS));
      schedulerTimer = setTimeout(scheduleQueue, delay);
      return;
    }

    availableTokens -= 1;
    activeSearches += 1;
    void runSearch(pending);
  }
}

async function runSearch(pending: PendingSearch): Promise<void> {
  const timeout = setTimeout(() => pending.controller.abort(), CLIENT_TIMEOUT_MS);
  try {
    const response = await openmrsFetch<unknown>(searchUrl(pending.request), {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: searchBody(pending.request).toString(),
      signal: pending.controller.signal,
    });
    if (pending.cancelled) {
      return;
    }

    const receivedAt = Date.now();
    const result = parseSearchResponse(pending.request, response.data, receivedAt);
    if (result.status !== 'unavailable') {
      remember(pending.key, result);
    }
    pending.listeners.forEach((listener) => listener(result));
  } catch (_error) {
    if (!pending.cancelled) {
      pending.listeners.forEach((listener) => listener({ status: 'unavailable' }));
    }
  } finally {
    clearTimeout(timeout);
    activeSearches -= 1;
    if (pendingByKey.get(pending.key) === pending) {
      pendingByKey.delete(pending.key);
    }
    scheduleQueue();
  }
}

function searchUrl(request: OrderHintRequest): string {
  const resource = request.kind === 'price' ? 'ChargeItemDefinition' : 'InventoryItem';
  return `${fhirBaseUrl}/${resource}/_search`;
}

function searchBody(request: OrderHintRequest): URLSearchParams {
  const body = new URLSearchParams();
  body.set('code', request.orderableUuid);
  if (request.kind === 'price') {
    body.set('subject', request.patientUuid);
  }
  body.set('location', request.locationUuid);
  return body;
}

function remember(
  key: string,
  result: Exclude<OrderHintSearchResult, { status: 'unavailable' }>,
): void {
  cache.delete(key);
  cache.set(key, { result });
  while (cache.size > MAX_CACHED_CONTEXTS) {
    const oldestKey = cache.keys().next().value;
    if (typeof oldestKey !== 'string') {
      break;
    }
    cache.delete(oldestKey);
  }
}

function parseSearchResponse(request: OrderHintRequest, value: unknown, receivedAt: number): OrderHintSearchResult {
  try {
    if (request.kind === 'availability' && isNonStockableOutcome(value)) {
      return { status: 'not-applicable', expiresAt: receivedAt + AVAILABILITY_HINT_FRESHNESS_MS };
    }
    return request.kind === 'price'
      ? parsePriceResponse(request, value, receivedAt)
      : parseAvailabilityResponse(request, value, receivedAt);
  } catch (_error) {
    return { status: 'unavailable' };
  }
}

function parsePriceResponse(request: PriceHintRequest, value: unknown, receivedAt: number): OrderHintSearchResult {
  const resource = requireSingleMatch(value, 'ChargeItemDefinition', request.orderableUuid);
  requireOrderableCoding(resource.code, request.orderableUuid, false);
  requireEqual(resource.status, 'active');

  const context = requireContext(resource);
  requireEqual(extensionString(context, 'patient'), request.patientUuid);
  requireEqual(extensionString(context, 'orderable'), request.orderableUuid);
  requireEqual(extensionString(context, 'location'), request.locationUuid);
  const productUom = extensionString(context, 'productUom');
  const quantityBasis = extensionRecord(context, 'quantityBasis', 'valueQuantity');
  requireEqual(quantityBasis.value, 1);
  requireEqual(quantityBasis.unit, productUom);
  requireNonEmptyString(quantityBasis.code);
  requireEqual(extensionString(context, 'taxTreatment'), 'excluded-not-evaluated');
  requireContextDigest(context);

  const computedAt = extensionString(context, 'computedAt', 'valueInstant');
  const expiresAt = requireFreshTimestamp(resource, computedAt, receivedAt, PRICE_HINT_FRESHNESS_MS);
  requireSameInstant(resource.date, computedAt);

  const propertyGroups = requireArray(resource.propertyGroup);
  requireEqual(propertyGroups.length, 1);
  const group = requireRecord(propertyGroups[0]);
  const components = requireArray(group.priceComponent);
  requireEqual(components.length, 1);
  const component = requireRecord(components[0]);
  requireEqual(component.type, 'base');
  const amount = requireRecord(component.amount);
  const amountValue = requireNonNegativeNumber(amount.value);
  const currency = requireNonEmptyString(amount.currency);
  if (!/^[A-Z]{3}$/.test(currency)) {
    throw new Error('invalid currency');
  }

  return {
    status: 'ready',
    expiresAt,
    hint: {
      amount: amountValue,
      currency,
      productUom,
      computedAt,
      locationUuid: request.locationUuid,
    },
  };
}

function parseAvailabilityResponse(
  request: AvailabilityHintRequest,
  value: unknown,
  receivedAt: number,
): OrderHintSearchResult {
  const resource = requireSingleMatch(value, 'InventoryItem', request.orderableUuid);
  requireOrderableCoding(resource.code, request.orderableUuid, true);
  requireEqual(resource.status, 'active');

  const context = requireContext(resource);
  requireEqual(extensionString(context, 'orderable'), request.orderableUuid);
  requireEqual(extensionString(context, 'location'), request.locationUuid);
  requireEqual(extensionBoolean(context, 'reservationsDeducted'), true);
  requireEqual(extensionBoolean(context, 'childLocationsIncluded'), true);
  requireEqual(extensionBoolean(context, 'expirationExcluded'), true);
  requireEqual(extensionBoolean(context, 'reservationMade'), false);
  requireContextDigest(context);

  const computedAt = extensionString(context, 'computedAt', 'valueInstant');
  const expiresAt = requireFreshTimestamp(resource, computedAt, receivedAt, AVAILABILITY_HINT_FRESHNESS_MS);
  const quantity = requireRecord(resource.netContent);
  const quantityValue = requireNonNegativeNumber(quantity.value);
  const productUom = requireNonEmptyString(quantity.unit);
  requireNonEmptyString(quantity.code);

  return {
    status: 'ready',
    expiresAt,
    hint: {
      quantity: quantityValue,
      productUom,
      computedAt,
      locationUuid: request.locationUuid,
    },
  };
}

function isNonStockableOutcome(value: unknown): boolean {
  const bundle = requireRecord(value);
  if (bundle.resourceType !== 'Bundle' || bundle.type !== 'searchset' || bundle.total !== 0) {
    return false;
  }
  const entries = requireArray(bundle.entry);
  if (entries.length !== 1) {
    return false;
  }
  const entry = requireRecord(entries[0]);
  const search = requireRecord(entry.search);
  const resource = requireRecord(entry.resource);
  const issues = requireArray(resource.issue);
  if (search.mode !== 'outcome' || resource.resourceType !== 'OperationOutcome' || issues.length !== 1) {
    return false;
  }
  const issue = requireRecord(issues[0]);
  const details = requireRecord(issue.details);
  const coding = requireArray(details.coding).map(requireRecord);
  return (
    issue.severity === 'information' &&
    issue.code === 'not-supported' &&
    issue.diagnostics === 'SRX_AVAILABILITY_NOT_APPLICABLE_NON_STOCKABLE' &&
    coding.some(
      (entry) =>
        entry.system === SRX_OPERATION_OUTCOME_SYSTEM && entry.code === 'not-applicable/non-stockable',
    )
  );
}

function requireSingleMatch(value: unknown, resourceType: string, orderableUuid: string): Record<string, unknown> {
  const bundle = requireRecord(value);
  requireEqual(bundle.resourceType, 'Bundle');
  requireEqual(bundle.type, 'searchset');
  requireEqual(bundle.total, 1);
  const entries = requireArray(bundle.entry);
  requireEqual(entries.length, 1);
  const entry = requireRecord(entries[0]);
  requireEqual(requireRecord(entry.search).mode, 'match');
  const resource = requireRecord(entry.resource);
  requireEqual(resource.resourceType, resourceType);
  requireEqual(resource.id, orderableUuid);
  return resource;
}

function requireOrderableCoding(value: unknown, orderableUuid: string, codeIsArray: boolean): void {
  const concepts = codeIsArray ? requireArray(value).map(requireRecord) : [requireRecord(value)];
  if (concepts.length !== 1) {
    throw new Error('invalid code cardinality');
  }
  const coding = requireArray(concepts[0].coding).map(requireRecord);
  if (
    coding.length !== 1 ||
    coding[0].system !== OPENMRS_INVENTORY_ITEM_SYSTEM ||
    coding[0].code !== orderableUuid
  ) {
    throw new Error('invalid orderable coding');
  }
}

function requireContext(resource: Record<string, unknown>): Array<Record<string, unknown>> {
  const contexts = requireArray(resource.extension)
    .map(requireRecord)
    .filter((extension) => extension.url === ORDER_HINT_CONTEXT_URL);
  if (contexts.length !== 1) {
    throw new Error('invalid context cardinality');
  }
  return requireArray(contexts[0].extension).map(requireRecord);
}

function extensionString(
  context: Array<Record<string, unknown>>,
  name: string,
  valueField = 'valueString',
): string {
  return requireNonEmptyString(extensionRecord(context, name)[valueField]);
}

function extensionBoolean(context: Array<Record<string, unknown>>, name: string): boolean {
  const value = extensionRecord(context, name).valueBoolean;
  if (typeof value !== 'boolean') {
    throw new Error('invalid boolean extension');
  }
  return value;
}

function extensionRecord(
  context: Array<Record<string, unknown>>,
  name: string,
  valueField?: string,
): Record<string, unknown> {
  const matches = context.filter((extension) => extension.url === name);
  if (matches.length !== 1) {
    throw new Error('invalid nested extension cardinality');
  }
  return valueField ? requireRecord(matches[0][valueField]) : matches[0];
}

function requireContextDigest(context: Array<Record<string, unknown>>): void {
  const digest = extensionString(context, 'contextDigest');
  if (!/^[0-9a-f]{64}$/.test(digest)) {
    throw new Error('invalid context digest');
  }
}

function requireFreshTimestamp(
  resource: Record<string, unknown>,
  computedAt: string,
  receivedAt: number,
  freshnessMs: number,
): number {
  const computedAtMs = Date.parse(computedAt);
  if (!Number.isFinite(computedAtMs) || computedAtMs > receivedAt || receivedAt - computedAtMs > freshnessMs) {
    throw new Error('stale or future response');
  }
  const meta = requireRecord(resource.meta);
  requireSameInstant(meta.lastUpdated, computedAt);
  return computedAtMs + freshnessMs;
}

function requireSameInstant(value: unknown, expected: string): void {
  const actual = requireNonEmptyString(value);
  if (Date.parse(actual) !== Date.parse(expected)) {
    throw new Error('timestamp mismatch');
  }
}

function requireArray(value: unknown): Array<unknown> {
  if (!Array.isArray(value)) {
    throw new Error('expected array');
  }
  return value;
}

function requireRecord(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('expected object');
  }
  return value as Record<string, unknown>;
}

function requireNonEmptyString(value: unknown): string {
  if (typeof value !== 'string' || value.length === 0) {
    throw new Error('expected string');
  }
  return value;
}

function requireNonNegativeNumber(value: unknown): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
    throw new Error('expected non-negative number');
  }
  return value;
}

function requireEqual(actual: unknown, expected: unknown): void {
  if (actual !== expected) {
    throw new Error('unexpected value');
  }
}

export function resetOrderHintStateForTests(): void {
  cache.clear();
  pendingByKey.forEach((pending) => pending.controller.abort());
  pendingByKey.clear();
  queue.splice(0, queue.length);
  activeSearches = 0;
  availableTokens = RATE_LIMIT_BURST;
  lastTokenRefill = Date.now();
  if (schedulerTimer) {
    clearTimeout(schedulerTimer);
    schedulerTimer = null;
  }
}
