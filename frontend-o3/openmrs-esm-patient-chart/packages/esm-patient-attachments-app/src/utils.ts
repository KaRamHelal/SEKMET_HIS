import {
  type Attachment,
  type AttachmentResponse,
  type UploadedFile,
  attachmentUrl,
  createAttachment,
  formatDate,
  openmrsFetch,
} from '@openmrs/esm-framework';

export interface OrderLinkedAttachmentResponse extends AttachmentResponse {
  order?: { uuid: string; display?: string };
}

export function readFileAsString(file: File) {
  return new Promise<string>((resolve) => {
    if (file) {
      const reader = new FileReader();

      reader.addEventListener('load', () => {
        if (typeof reader.result === 'string') {
          resolve(reader.result);
        } else {
          resolve('');
        }
      });

      reader.addEventListener('error', () => {
        resolve('');
      });

      reader.readAsDataURL(file);
    } else {
      resolve('');
    }
  });
}

export interface AttachmentTableData extends Attachment {
  dateTimeValue: string;
  order?: { uuid: string; display?: string };
}

export function createGalleryEntry(data: OrderLinkedAttachmentResponse): AttachmentTableData {
  return {
    id: data.uuid,
    src: `${window.openmrsBase}${attachmentUrl}/${data.uuid}/bytes`,
    filename: data.filename.replace(/\.[^\\/.]+$/, ''),
    description: data.comment,
    dateTimeValue: data.dateTime,
    dateTime: formatDate(new Date(data.dateTime), {
      mode: 'wide',
    }),
    bytesMimeType: data.bytesMimeType,
    bytesContentFamily: data.bytesContentFamily,
    order: data.order,
  };
}

export function createOrderLinkedAttachment(
  patientUuid: string,
  fileToUpload: UploadedFile,
  orderUuid?: string,
) {
  if (!orderUuid) {
    return createAttachment(patientUuid, fileToUpload);
  }

  const formData = new FormData();
  formData.append('fileCaption', fileToUpload.fileDescription);
  formData.append('patient', patientUuid);
  formData.append('order', orderUuid);

  if (fileToUpload.file) {
    formData.append('file', fileToUpload.file, fileToUpload.fileName);
  } else {
    formData.append('file', new File([''], fileToUpload.fileName), fileToUpload.fileName);
    formData.append('base64Content', fileToUpload.base64Content);
  }

  return openmrsFetch(attachmentUrl, {
    method: 'POST',
    body: formData,
  });
}
