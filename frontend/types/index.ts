export type ModuleDefinition = {
  href: string;
  title: string;
  description: string;
};

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  environment: string;
};
