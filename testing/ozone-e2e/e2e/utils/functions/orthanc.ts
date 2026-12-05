import { expect, Page } from '@playwright/test';
import { ORTHANC_URL } from '../configs/globalSetup';

  export class Orthanc {
    private uploadedFixture = false;

    constructor(readonly page: Page) {}

    async open() {
      await this.page.goto(`${ORTHANC_URL}`);
    }

    async navigateToImageStudyForm() {
      await this.page.getByText('VIX', {exact: true}).nth(0).click();
      await expect(this.page.locator('i[title="Modify"]')).toBeVisible();
      await this.page.locator('i[title="Modify"]').click();
      await this.page.getByRole('button', { name: 'Modify Study tags' }).click();
      await this.page.getByRole('radio', { name: 'Modify the original study. (keeping the original DICOM UIDs)' }).check();
    }

    async readWorklist(orderUuid: string) {
      const response = await this.page.request.get(`${ORTHANC_URL}/worklists/${orderUuid}?format=short`);
      expect(response.ok(), `worklist read failed with HTTP ${response.status()}`).toBeTruthy();
      const worklist = await response.json();
      expect(worklist.ID).toBe(orderUuid);
      expect(worklist.Tags?.AccessionNumber).toBeTruthy();
      expect(worklist.Tags?.PatientID).toBeTruthy();
      expect(worklist.Tags?.StudyInstanceUID).toBeTruthy();
      return worklist.Tags as { AccessionNumber: string; PatientID: string; StudyInstanceUID: string };
    }

    async setExactStudyCorrelation(accessionNumber: string, patientId: string, studyInstanceUid: string) {
      const values = { AccessionNumber: accessionNumber, PatientID: patientId, StudyInstanceUID: studyInstanceUid };
      for (const [tag, value] of Object.entries(values)) {
        const input = this.page.locator(`//div[text()='${tag}']/following::input[1]`);
        await expect(input).toBeVisible();
        await input.fill(value);
      }
    }

    async expectWorklistAbsent(orderUuid: string) {
      await expect.poll(async () => {
        const response = await this.page.request.get(`${ORTHANC_URL}/worklists/${orderUuid}?format=short`);
        return response.status();
      }, {
        message: 'the fulfilled Orthanc worklist was not removed after exact attachment readback',
        timeout: 120_000,
        intervals: [2_000, 5_000, 10_000],
      }).toBe(404);
    }

    async clickOnModifyButton() {
      await this.page.getByRole('button', { name: 'Modify' }).click();
    }

    async uploadAttachments() {
      await this.page.getByText('Upload', { exact: true }).click();
      const filePath = './e2e/utils/support/upload/imageStudy.zip';
      const fileInput = this.page.locator('#filesUpload');
      await fileInput.setInputFiles(filePath);
      await expect(this.page.getByText('VIX - Extrémités')).toBeVisible();
      this.uploadedFixture = true;
    }

    async removeAttachments() {
      if (!this.uploadedFixture) {
        return;
      }
      await this.page.goto(`${ORTHANC_URL}/ui/app/index.html`);
      await this.page.getByRole('row', { name: 'VIX' }).getByRole('checkbox').check();
      await this.page.locator('//i[@title="Delete"]').click();
      await this.page.getByRole('button', { name: /delete/i }).click();
      this.uploadedFixture = false;
    }
}
