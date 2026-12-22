import type { components } from "./schema";

export type Pipeline = components["schemas"]["PipelineOut"];
export type PipelineCreate = components["schemas"]["PipelineCreate"];
export type ApiUser = components["schemas"]["UserOut"];
export type Team = components["schemas"]["TeamOut"];
export type Me = components["schemas"]["MeOut"];
export type Role = components["schemas"]["RolesIn"]["roles"][number];
