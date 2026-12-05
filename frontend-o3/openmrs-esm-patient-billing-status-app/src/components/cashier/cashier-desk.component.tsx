import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  DataTable,
  InlineLoading,
  InlineNotification,
  NumberInput,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableHeader,
  TableRow,
  Tag,
  Tile,
} from '@carbon/react';
import { showSnackbar, useConfig } from '@openmrs/esm-framework';
import { type Config } from '../../config-schema';
import {
  closeCashierSession,
  decideDiscount,
  decideRefund,
  openCashierSession,
  useCashierSession,
  useDiscountRequests,
  useRefundRequests,
} from '../../resources/cashier-desk.resource';
import { type FinancialDecision, type FinancialRequest } from '../../types';
import styles from './cashier.scss';

const failure = (error) => error?.responseBody?.error?.message || error?.message;

/** Odoo's native session states, labelled for the cashier. */
const sessionStates: Record<string, { key: string; label: string; tag: 'blue' | 'green' | 'purple' | 'gray' }> = {
  opening_control: { key: 'sessionStateOpening', label: 'Opening', tag: 'blue' },
  opened: { key: 'sessionStateOpen', label: 'Open', tag: 'green' },
  closing_control: { key: 'sessionStateClosing', label: 'Closing', tag: 'purple' },
  closed: { key: 'sessionStateClosed', label: 'Closed', tag: 'gray' },
};

/**
 * The cashier desk (HIS-0020 D218): the person's own cash session on a free Odoo cash desk, and the
 * discount and refund requests awaiting a decision. Odoo decides who may open, close or approve.
 */
const CashierDesk: React.FC = () => {
  const { t } = useTranslation();
  return (
    <div className={styles.page}>
      <h3 className={styles.section}>{t('cashierDesk', 'Cashier desk')}</h3>
      <CashSession />
      <PendingRequests
        title={t('discountRequests', 'Discount requests')}
        useRequests={useDiscountRequests}
        decide={decideDiscount}
        describe={(request) => `${request.patient ?? ''} · ${request.target ?? ''} · ${request.requested_discount}%`}
      />
      <PendingRequests
        title={t('refundRequests', 'Refund requests')}
        useRequests={useRefundRequests}
        decide={decideRefund}
        describe={(request) => `${request.patient ?? ''} · ${request.invoice ?? ''} · ${request.amount ?? 0} ${request.currency ?? ''}`}
      />
    </div>
  );
};

function CashSession() {
  const { t } = useTranslation();
  const { status, error, isLoading, mutate } = useCashierSession();
  const [openingCash, setOpeningCash] = useState(0);
  const [countedCash, setCountedCash] = useState(0);
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true);
    try {
      await action();
      showSnackbar({ kind: 'success', title: success });
      await mutate();
    } catch (cause) {
      showSnackbar({ kind: 'error', title: t('cashSessionActionFailed', 'Cash session action failed'), subtitle: failure(cause) });
    } finally {
      setBusy(false);
    }
  };

  const { erpActivationUrl } = useConfig<Config>();
  const erpAccountMissing = status?.erpAccount === 'missing';

  useEffect(() => {
    // Odoo creates the person's ERP account at their first Odoo sign-in; pass through it once and
    // come back here (HIS-0020 D222).
    if (erpAccountMissing && erpActivationUrl) {
      window.location.assign(erpActivationUrl);
    }
  }, [erpAccountMissing, erpActivationUrl]);

  if (isLoading || (erpAccountMissing && erpActivationUrl)) {
    return (
      <InlineLoading
        description={
          erpAccountMissing
            ? t('activatingErpAccount', 'Activating your ERP account')
            : t('loadingCashSession', 'Loading cash session')
        }
      />
    );
  }
  if (erpAccountMissing) {
    return (
      <InlineNotification
        kind="error"
        lowContrast
        hideCloseButton
        title={t('erpAccountMissing', 'Your ERP account is not active yet')}
        subtitle={t('erpAccountMissingHelp', 'Open SEKMET ERP once from the launcher, then return to the cashier desk.')}
      />
    );
  }
  if (error) {
    return <InlineNotification kind="error" lowContrast hideCloseButton title={t('cashSessionUnavailable', 'Cash session unavailable')} subtitle={failure(error)} />;
  }
  const session = status?.session || null;

  return (
    <Tile className={styles.section}>
      <h4>{t('myCashSession', 'My cash session')}</h4>
      {session ? (
        <>
          <p>
            {session.desk} · {session.name} ·{' '}
            <Tag type={sessionStates[session.state]?.tag ?? 'gray'}>
              {sessionStates[session.state] ? t(sessionStates[session.state].key, sessionStates[session.state].label) : session.state}
            </Tag>
          </p>
          <p>
            {t('openingCash', 'Opening cash')}: {session.opening_cash.toFixed(2)} {session.currency} ·{' '}
            {t('expectedCash', 'Expected cash')}: {session.expected_cash.toFixed(2)} {session.currency}
          </p>
          {session.state === 'opening_control' ? (
            <div className={styles.actions}>
              <NumberInput id="start-opening-cash" label={t('openingCash', 'Opening cash')} min={0} step={0.01} value={openingCash} onChange={(_event, { value }) => setOpeningCash(Number(value))} />
              <Button disabled={busy} onClick={() => run(() => openCashierSession(session.desk_id, openingCash), t('cashSessionOpened', 'Cash session opened'))}>
                {t('startSession', 'Start session')}
              </Button>
            </div>
          ) : (
            <div className={styles.actions}>
              <NumberInput id="counted-cash" label={t('countedCash', 'Counted cash')} min={0} step={0.01} value={countedCash} onChange={(_event, { value }) => setCountedCash(Number(value))} />
              <Button kind="danger" disabled={busy} onClick={() => run(() => closeCashierSession(countedCash), t('cashSessionClosed', 'Cash session closed'))}>
                {t('closeSession', 'Close session')}
              </Button>
            </div>
          )}
        </>
      ) : (
        <>
          <p>{t('noOpenCashSession', 'You have no open cash session. Open one on a free cash desk to collect cash.')}</p>
          <NumberInput id="opening-cash" label={t('openingCash', 'Opening cash')} min={0} step={0.01} value={openingCash} onChange={(_event, { value }) => setOpeningCash(Number(value))} />
          <DataTable
            rows={(status?.desks ?? []).map((desk) => ({ ...desk, id: String(desk.id) }))}
            headers={[
              { key: 'name', header: t('cashDesk', 'Cash desk') },
              { key: 'session_user', header: t('inUseBy', 'In use by') },
              { key: 'action', header: '' },
            ]}
          >
            {({ rows, headers, getHeaderProps, getTableProps }) => (
              <TableContainer>
                <Table {...getTableProps()}>
                  <TableHead>
                    <TableRow>
                      {headers.map((header) => (
                        <TableHeader key={header.key} {...getHeaderProps({ header })}>
                          {header.header}
                        </TableHeader>
                      ))}
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {rows.map((row) => {
                      const desk = status.desks.find((candidate) => String(candidate.id) === row.id);
                      return (
                        <TableRow key={row.id}>
                          <TableCell>{desk.name}</TableCell>
                          <TableCell>{desk.session_user || t('free', 'Free')}</TableCell>
                          <TableCell>
                            <Button
                              size="sm"
                              disabled={busy || Boolean(desk.session_state)}
                              onClick={() => run(() => openCashierSession(desk.id, openingCash), t('cashSessionOpened', 'Cash session opened'))}
                            >
                              {t('openSession', 'Open session')}
                            </Button>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </TableContainer>
            )}
          </DataTable>
        </>
      )}
    </Tile>
  );
}

interface PendingRequestsProps {
  title: string;
  useRequests: (patientUuid?: string, state?: string) => {
    requests: Array<FinancialRequest>;
    error: Error;
    isLoading: boolean;
    mutate: () => Promise<unknown>;
  };
  decide: (id: number, decision: FinancialDecision) => Promise<unknown>;
  describe: (request: FinancialRequest) => string;
}

function PendingRequests({ title, useRequests, decide, describe }: PendingRequestsProps) {
  const { t } = useTranslation();
  const { requests, error, isLoading, mutate } = useRequests(undefined, 'submitted');
  const [busy, setBusy] = useState<number>();

  const act = async (request: FinancialRequest, decision: FinancialDecision) => {
    setBusy(request.id);
    try {
      await decide(request.id, decision);
      showSnackbar({ kind: 'success', title: t('requestDecided', '{{name}}: {{decision}}', { name: request.name, decision }) });
      await mutate();
    } catch (cause) {
      showSnackbar({ kind: 'error', title: t('decisionFailed', 'Decision failed'), subtitle: failure(cause) });
    } finally {
      setBusy(undefined);
    }
  };

  return (
    <Tile className={styles.section}>
      <h4>{title}</h4>
      {isLoading ? <InlineLoading /> : null}
      {error ? <InlineNotification kind="error" lowContrast hideCloseButton title={t('requestsUnavailable', 'Requests unavailable')} subtitle={failure(error)} /> : null}
      {!isLoading && !error && requests.length === 0 ? <p>{t('noPendingRequests', 'Nothing is waiting for a decision.')}</p> : null}
      {requests.map((request) => (
        <div key={request.id} className={styles.actions}>
          <span>
            <strong>{request.name}</strong> · {describe(request)} · {request.reason} · {t('requestedBy', 'by {{name}}', { name: request.requester })}
          </span>
          <Button size="sm" kind="primary" disabled={busy === request.id} onClick={() => act(request, 'approve')}>
            {t('approve', 'Approve')}
          </Button>
          <Button size="sm" kind="danger--tertiary" disabled={busy === request.id} onClick={() => act(request, 'reject')}>
            {t('reject', 'Reject')}
          </Button>
        </div>
      ))}
    </Tile>
  );
}

export default CashierDesk;
