{{- define "k8slab.name" -}}{{ .Chart.Name }}{{- end -}}
{{- define "k8slab.fullname" -}}{{ printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" }}{{- end -}}
{{- define "k8slab.labels" -}}
app.kubernetes.io/name: {{ include "k8slab.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Values.image.tag | default .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}
{{- define "k8slab.selector" -}}
app.kubernetes.io/name: {{ include "k8slab.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
