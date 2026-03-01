export interface ElementMark {
  label: string
  selector: string
  sample_text: string
  role: 'field' | 'pagination' | 'detail_link'
  /** href attribute — populated when user clicks a link element */
  href?: string
  /** Detected URL template for pagination, e.g. "?page={page}" */
  url_pattern?: string
  /** Which page this mark came from (for detail-page marks) */
  source_url?: string
}

export interface AgentStep {
  type: 'status' | 'tool_call' | 'tool_result' | 'text' | 'error'
  message?: string
  name?: string
  arguments?: any
  result?: string
  content?: string
  expanded?: boolean
}
