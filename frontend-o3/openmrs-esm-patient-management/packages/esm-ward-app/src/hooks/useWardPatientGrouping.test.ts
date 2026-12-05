import { renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useWardPatientGrouping } from './useWardPatientGrouping';
import { useAdmissionLocation } from './useAdmissionLocation';
import { useInpatientAdmission } from './useInpatientAdmission';
import { useInpatientRequest } from './useInpatientRequest';
import { useInpatientAdmissionByPatients } from './useInpatientAdmissionByPatients';
import useWardLocation from './useWardLocation';

vi.mock('./useAdmissionLocation', () => ({ useAdmissionLocation: vi.fn() }));
vi.mock('./useInpatientAdmission', () => ({ useInpatientAdmission: vi.fn() }));
vi.mock('./useInpatientRequest', () => ({ useInpatientRequest: vi.fn() }));
vi.mock('./useInpatientAdmissionByPatients', () => ({ useInpatientAdmissionByPatients: vi.fn() }));
vi.mock('./useWardLocation', () => ({ default: vi.fn() }));

describe('useWardPatientGrouping', () => {
  beforeEach(() => {
    vi.mocked(useWardLocation).mockReturnValue({ location: { uuid: 'ward' } } as never);
    vi.mocked(useAdmissionLocation).mockReturnValue({ admissionLocation: { bedLayouts: [] }, isLoading: false } as never);
    vi.mocked(useInpatientAdmission).mockReturnValue({ data: [], isLoading: false } as never);
    vi.mocked(useInpatientRequest).mockReturnValue({ inpatientRequests: [], isLoading: false } as never);
    vi.mocked(useInpatientAdmissionByPatients).mockReturnValue({ data: [], isLoading: false } as never);
  });

  it('surfaces an HTTP-200 authorization body instead of dereferencing its missing patient', () => {
    vi.mocked(useInpatientAdmission).mockReturnValue({ data: [undefined], isLoading: false } as never);
    vi.mocked(useInpatientRequest).mockReturnValue({ inpatientRequests: [undefined], isLoading: false } as never);

    const { result } = renderHook(() => useWardPatientGrouping());

    expect(result.current.inpatientAdmissionResponse.error).toBeInstanceOf(Error);
    expect(result.current.inpatientRequestResponse.error).toBeInstanceOf(Error);
    expect(result.current.inpatientRequestResponse.inpatientRequests).toBeUndefined();
    expect(result.current.allWardPatientUuids.size).toBe(0);
  });
});
