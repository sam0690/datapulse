import type { components } from "./schema";

export type Pipeline = components["schemas"]["PipelineOut"];
export type PipelineCreate = components["schemas"]["PipelineCreate"];
export type ApiUser = components["schemas"]["UserOut"];
export type Team = components["schemas"]["TeamOut"];
export type Me = components["schemas"]["MeOut"];
export type Role = components["schemas"]["RolesIn"]["roles"][number];

export type Incident = components["schemas"]["IncidentOut"];
export type IncidentListItem = components["schemas"]["IncidentListItem"];
export type TimelineEvent = components["schemas"]["EventOut"];
export type IncidentComment = components["schemas"]["CommentOut"];
export type IncidentLink = components["schemas"]["LinkOut"];
export type IncidentFamily = components["schemas"]["FamilyOut"];
export type Cause = components["schemas"]["CauseOut"];
export type Attachment = components["schemas"]["AttachmentOut"];
export type IncidentStatus = Incident["status"];
export type Severity = Incident["severity"];

export type SimilarIncident = components["schemas"]["SimilarOut"];
export type PipelineStats = components["schemas"]["PipelineStats"];
