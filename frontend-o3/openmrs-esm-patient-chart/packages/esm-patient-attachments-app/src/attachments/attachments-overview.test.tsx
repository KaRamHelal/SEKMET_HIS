import React from 'react';
import { vi, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import AttachmentsOverview from './attachments-overview.component';
import { openmrsFetch, showModal, useAttachments } from '@openmrs/esm-framework';
import { type Order, usePatientOrders } from '@openmrs/esm-patient-common-lib';

const mockUseAttachments = vi.mocked(useAttachments);
const mockUsePatientOrders = vi.mocked(usePatientOrders);
const mockOpenmrsFetch = vi.mocked(openmrsFetch);
const mockShowModal = vi.mocked(showModal);

vi.mock('@openmrs/esm-patient-common-lib', async () => ({
  ...((await vi.importActual('@openmrs/esm-patient-common-lib')) as object),
  usePatientOrders: vi.fn(),
}));

beforeEach(() => {
  mockUsePatientOrders.mockReturnValue({
    data: [],
    error: undefined,
    isLoading: false,
    isValidating: false,
    mutate: vi.fn(),
  });
});

it('renders a loading skeleton when attachments are loading', () => {
  mockUseAttachments.mockReturnValue({
    data: [],
    error: null,
    isLoading: true,
    isValidating: false,
    mutate: vi.fn(),
  });

  render(<AttachmentsOverview patientUuid="test-uuid" />);

  expect(screen.getByRole('progressbar')).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});

it('renders an empty state if attachments are not available', () => {
  mockUseAttachments.mockReturnValue({
    data: [],
    error: null,
    isLoading: false,
    isValidating: false,
    mutate: vi.fn(),
  });

  render(<AttachmentsOverview patientUuid="test-uuid" />);

  expect(screen.getByText(/There are no attachments to display for this patient/i)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /record attachments/i })).toBeInTheDocument();
});

it('passes the selected existing test order to the existing attachment upload route', async () => {
  const user = userEvent.setup();
  const order = {
    uuid: 'test-order-uuid',
    orderNumber: 'LAB-001',
    display: 'Complete blood count',
    type: 'testorder',
    action: 'NEW',
  } as unknown as Order;
  mockUsePatientOrders.mockReturnValue({
    data: [order],
    error: undefined,
    isLoading: false,
    isValidating: false,
    mutate: vi.fn(),
  });
  mockUseAttachments.mockReturnValue({
    data: [
      {
        uuid: 'existing-attachment',
        filename: 'existing.pdf',
        comment: 'Existing report',
        dateTime: '2026-09-12T08:00:00.000Z',
        bytesMimeType: 'application/pdf',
        bytesContentFamily: 'PDF',
      },
    ],
    error: null,
    isLoading: false,
    isValidating: false,
    mutate: vi.fn(),
  });
  let saveFile!: (file: {
    file: File;
    fileName: string;
    fileDescription: string;
    base64Content: string;
    fileType: string;
  }) => Promise<unknown>;
  mockShowModal.mockImplementation((_name, props) => {
    saveFile = props.saveFile as typeof saveFile;
    return vi.fn();
  });
  mockOpenmrsFetch.mockResolvedValue({ ok: true, status: 201, data: { uuid: 'new-attachment' } } as never);

  render(<AttachmentsOverview patientUuid="patient-uuid" />);

  await user.click(screen.getByRole('combobox', { name: /link to order/i }));
  await user.click(screen.getByRole('option', { name: /LAB-001.*Complete blood count/i }));
  await user.click(screen.getByRole('button', { name: /^add\b/i }));
  await saveFile({
    file: new File(['report'], 'report.pdf', { type: 'application/pdf' }),
    fileName: 'report.pdf',
    fileDescription: 'External laboratory report',
    base64Content: '',
    fileType: 'application/pdf',
  });

  const request = mockOpenmrsFetch.mock.calls.at(-1)?.[1];
  expect(request).toBeDefined();
  expect(request).toEqual(expect.objectContaining({ method: 'POST', body: expect.any(FormData) }));
  expect((request!.body as FormData).get('patient')).toBe('patient-uuid');
  expect((request!.body as FormData).get('order')).toBe('test-order-uuid');
});
