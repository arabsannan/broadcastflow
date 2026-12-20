// Fictional contacts for the public demo. The numbers come from ranges
// reserved for films and TV (US 555-01xx, Australia 0491 570 1xx), so they
// belong to nobody. The last row is invalid on purpose, to show validation.
const SAMPLE_CSV = `Name,Number,Event
Ama Mensah,+12025550101,Sunday service
Kofi Boateng,+12025550102,Sunday service
Esi Owusu,+13125550103,Youth night
Yaw Asante,+14155550104,Youth night
Abena Darko,+61491570156,Choir practice
Kwame Osei,+61491570157,Choir practice
Sam Taylor,12345,Sunday service
`;

export const SAMPLE_FILE_NAME = "sample-contacts.csv";

/** The sample contacts as a file, uploaded like any other. */
export function sampleContactsFile(): File {
  return new File([SAMPLE_CSV], SAMPLE_FILE_NAME, { type: "text/csv" });
}
