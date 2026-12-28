import type { components, paths } from "./schema";

/* Request bodies by schema name, and the query string a GET path takes. */
export type Schemas = components["schemas"];
export type QueryOf<P extends keyof paths> = paths[P] extends { get: { parameters: { query?: infer Q } } } ? Q : never;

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

export type Board = components["schemas"]["BoardOut"];
export type BoardView = components["schemas"]["BoardView"];
export type BoardStatus = components["schemas"]["StatusOut"];
export type Task = components["schemas"]["TaskOut"];
export type TaskCard = components["schemas"]["TaskCard"];
export type TaskEvent = components["schemas"]["EventOut"];
export type TaskComment = components["schemas"]["CommentOut"];
export type Priority = Task["priority"];
export type TaskType = Task["type"];

export type ShiftTemplate = components["schemas"]["TemplateOut"];
export type Shift = components["schemas"]["ShiftOut"];
export type HandoverCard = components["schemas"]["HandoverCard"];
export type Handover = components["schemas"]["HandoverOut"];
export type HandoverItem = components["schemas"]["HandoverItemOut"];

export type PipelineDoc = components["schemas"]["DocOut"];
export type DocStage = components["schemas"]["StageOut"];
export type DocAsset = components["schemas"]["AssetOut"];
export type DocFlowIn = components["schemas"]["FlowIn"];
