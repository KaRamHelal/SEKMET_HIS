import { describe, expect, it, vi } from 'vitest';
import * as mock from '../mock';

describe('@openmrs/esm-framework/mock', () => {
  it('should have a working goBackInHistory function', () => {
    mock.navigate({ to: '/test' });
    const history = mock.getHistory();
    mock.goBackInHistory({ toUrl: history[0] });
    expect(mock.getHistory()).toEqual([history[0]]);
    expect(mock.navigate).toHaveBeenCalled();
  });

  it.each([
    'getConfig',
    'isDesktop',
    'openmrsFetch',
    'registerExtension',
    'setSessionLocation',
    'useAppContext',
    'useDefineAppContext',
    'useEmrConfiguration',
    'useLayoutType',
    'usePagination',
    'userHasAccess',
  ])('should expose %s as a dependency double, not its production implementation', (name) => {
    expect(vi.isMockFunction(mock[name])).toBe(true);
  });

  it('should render core action translations in consumer tests', () => {
    expect(mock.getCoreTranslation('save')).toBe('Save');
    expect(mock.getCoreTranslation('cancel')).toBe('Cancel');
    expect(mock.getCoreTranslation('delete')).toBe('Delete');
    expect(mock.getCoreTranslation('loading')).toBe('Loading');
  });
});
