// Deploy as a web app. Set FOLDER_ID and STUDY_SUBMIT_TOKEN in Script Properties.
function doPost(e) {
  try {
    return collectSubmission(e);
  } catch (error) {
    console.error(error);
    return collectorResponse({error: 'collector_failed'});
  }
}

function collectSubmission(e) {
  const settings = PropertiesService.getScriptProperties();
  const body = JSON.parse(e.postData.contents);
  const token = settings.getProperty('STUDY_SUBMIT_TOKEN');
  if (!token) return collectorResponse({error: 'missing_token'});
  if (body.token !== token) return collectorResponse({error: 'token_mismatch'});
  if (typeof body.payload !== 'string' || body.payload.length > 4000000) {
    return collectorResponse({error: 'invalid_payload'});
  }
  const data = JSON.parse(body.payload);
  if (data.format !== 'memory-study-submission-v1' || !data.ratings || !data.memory_feedback) {
    return collectorResponse({error: 'invalid_payload'});
  }
  const folderId = settings.getProperty('FOLDER_ID');
  if (!folderId) return collectorResponse({error: 'missing_folder'});
  const receipt = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, body.payload, Utilities.Charset.UTF_8)
    .map(b => (b & 255).toString(16).padStart(2, '0')).join('');
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const folder = DriveApp.getFolderById(folderId);
    const name = receipt + '.json';
    if (!folder.getFilesByName(name).hasNext()) {
      folder.createFile(name, body.payload, MimeType.PLAIN_TEXT);
    }
  } catch (error) {
    console.error(error);
    return collectorResponse({error: 'drive_failed'});
  } finally {
    lock.releaseLock();
  }
  return collectorResponse({receipt});
}

function collectorResponse(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}
