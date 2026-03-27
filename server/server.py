#!/usr/bin/env python3
"""
Local LLM Sidecar - Agent Runtime
HTTP API server for Chrome extension to interact with local agent

Endpoints:
- POST /ingest - Ingest timeline events (append-only)
- POST /verify - Verify events
- POST /extract - Extract events from conversation
- POST /summary - Summarize conversation turn
- GET /status - Health check
"""

import json
import sqlite3
import os
import sys
from datetime import datetime
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading

# Add current directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from codex_client import call_codex
from local_llm_client import call_local_llm
from storage import Storage
from log_utils import get_agent_runtime_log_file, write_log, get_timestamped_filename

class AgentRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Agent Runtime"""
    
    def __init__(self, *args, storage=None, **kwargs):
        self.storage = storage
        super().__init__(*args, **kwargs)
    
    def do_OPTIONS(self):
        """Handle CORS preflight"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def do_GET(self):
        """Handle GET requests"""
        parsed_path = urlparse(self.path)
        
        if parsed_path.path == '/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            response = {
                "status": "running",
                "service": "LLM Sidecar Agent Runtime",
                "version": "0.1.0",
                "storage": "sqlite"
            }
            self.wfile.write(json.dumps(response).encode())
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_POST(self):
        """Handle POST requests"""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
        except json.JSONDecodeError:
            self._send_error(400, "Invalid JSON")
            return
        
        # Route requests
        if path == '/ingest':
            self._handle_ingest(data)
        elif path == '/verify':
            self._handle_verify(data)
        elif path == '/extract':
            self._handle_extract(data)
        elif path == '/summary':
            self._handle_summary(data)
        else:
            self._send_error(404, f"Unknown endpoint: {path}")
    
    def _handle_ingest(self, data):
        """Ingest timeline events (append-only)"""
        try:
            events = data.get('events', [])
            conversation_id = data.get('conversation_id')
            
            if not events:
                self._send_error(400, "No events provided")
                return
            
            if not conversation_id:
                self._send_error(400, "conversation_id required")
                return
            
            # Store events (append-only)
            stored = self.storage.ingest_events(conversation_id, events)
            
            self._send_json(200, {
                "success": True,
                "ingested": len(stored),
                "conversation_id": conversation_id
            })
        except Exception as e:
            self._send_error(500, f"Ingest failed: {str(e)}")
    
    def _handle_verify(self, data):
        """Verify events"""
        try:
            conversation_id = data.get('conversation_id')
            if not conversation_id:
                self._send_error(400, "conversation_id required")
                return
            
            # Get events for verification
            events = self.storage.get_events(conversation_id)
            
            # TODO: Implement verification logic
            verified = len(events)
            
            self._send_json(200, {
                "success": True,
                "verified": verified,
                "conversation_id": conversation_id
            })
        except Exception as e:
            self._send_error(500, f"Verify failed: {str(e)}")
    
    def _handle_extract(self, data):
        """Extract events from conversation - processes turns in batches (one turn per call)"""
        try:
            turns = data.get('turns', [])
            conversation_id = data.get('conversation_id')
            
            self.log_message("Extract request received: conversation_id=%s, turns=%d", 
                           conversation_id or 'default', len(turns))
            
            if not turns:
                self._send_error(400, "No turns provided")
                return
            
            # Check if client wants streaming response
            stream = data.get('stream', False)
            
            # Get extraction mode (default: 'idea' for idea-level extraction)
            extraction_mode = data.get('extraction_mode', 'idea')
            if extraction_mode not in ['idea', 'sentence']:
                extraction_mode = 'idea'  # Default to idea-level
            self.log_message("Using extraction mode: %s", extraction_mode)
            
            # Get model provider (default: 'codex')
            model_provider = data.get('model_provider', 'codex')
            model_name = data.get('model', None)  # Optional model name for local_llm
            self.log_message("Using model provider: %s", model_provider)
            if model_name:
                self.log_message("Using model: %s", model_name)
            
            # Process each turn separately (batch processing)
            all_events = []
            import time
            total_start_time = time.time()
            
            # If streaming, send progress updates
            if stream:
                self._send_streaming_header()
            
            for i, turn in enumerate(turns, 1):
                # Ensure turn_id is set
                if 'turn_id' not in turn:
                    turn['turn_id'] = i
                
                turn_role = turn.get('role', 'unknown')
                turn_text = turn.get('raw_text', '')
                turn_id = turn.get('turn_id', i)
                
                self.log_message("Processing turn %d/%d (turn_id=%d): role=%s, text_length=%d", 
                               i, len(turns), turn_id, turn_role, len(turn_text))
                
                # Build extraction prompt for single turn (ensure turn_id is set)
                turn_with_id = dict(turn)
                turn_with_id['turn_id'] = turn_id
                prompt = self._build_extraction_prompt([turn_with_id], extraction_mode=extraction_mode)
                self.log_message("Turn %d prompt length: %d characters, %d words", 
                               i, len(prompt), len(prompt.split()))
                
                # Save prompt to log directory
                prompt_file = str(get_timestamped_filename(
                    prefix=f"turn{i}_prompt",
                    suffix=".txt",
                    subdir="inputs"
                ))
                with open(prompt_file, 'w', encoding='utf-8') as f:
                    f.write(prompt)
                self.log_message("Turn %d prompt saved to: %s", i, prompt_file)
                
                # Call LLM for this turn (Codex or Local LLM)
                provider_name = "Codex" if model_provider == 'codex' else "Local LLM"
                self.log_message("Calling %s for turn %d...", provider_name, i)
                turn_start_time = time.time()
                
                if model_provider == 'local_llm':
                    llm_response = call_local_llm(
                        prompt=prompt,
                        model=model_name,  # Use provided model name or None (defaults to qwen7b-work)
                        temperature=0.1,
                        max_tokens=4000
                    )
                else:
                    # Default to codex
                    llm_response = call_codex(
                        prompt=prompt,
                        temperature=0.1,
                        max_tokens=4000
                    )
                
                turn_elapsed = time.time() - turn_start_time
                self.log_message("Turn %d %s response received in %.2f seconds", i, provider_name, turn_elapsed)
                
                # Check for errors
                if 'error' in llm_response:
                    error_msg = llm_response['error']
                    self.log_message("Turn %d %s error: %s", i, provider_name, error_msg)
                    # Continue with next turn instead of failing completely
                    if 'Connection refused' in error_msg or 'Failed to establish' in error_msg:
                        self.log_message("Turn %d: Skipping due to %s connection error", i, provider_name)
                        continue
                    else:
                        self.log_message("Turn %d: Skipping due to %s error", i, provider_name)
                        continue
                
                # Extract JSON from response
                content = llm_response.get('choices', [{}])[0].get('message', {}).get('content', '')
                if not content:
                    self.log_message("Turn %d: Empty response, skipping", i)
                    continue
                
                self.log_message("Turn %d response length: %d characters", i, len(content))
                self.log_message("Turn %d %s output preview (first 500 chars): %s...", i, provider_name, content[:500])
                self.log_message("Turn %d %s full output:\n%s", i, provider_name, content)
                self.log_message("Turn %d --- End of %s output ---", i, provider_name)
                
                # Save output to log directory
                output_file = str(get_timestamped_filename(
                    prefix=f"turn{i}_{model_provider}_output",
                    suffix=".txt",
                    subdir="outputs"
                ))
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                self.log_message("Turn %d %s output saved to: %s", i, provider_name, output_file)
                
                try:
                    turn_events = self._parse_extraction_response(content)
                    # Ensure turn_id and role are set correctly
                    for event in turn_events:
                        if 'turn_id' not in event or event.get('turn_id') != turn_id:
                            event['turn_id'] = turn_id
                        if 'role' not in event or event.get('role') != turn_role:
                            event['role'] = turn_role
                        # Truncate text if too long (for display, but keep full text in storage)
                        if 'text' in event and len(event['text']) > 10000:
                            # Keep full text but add truncated version for display
                            event['text_full'] = event['text']
                            event['text'] = event['text'][:10000] + '... [truncated, see text_full]'
                    turn_events = self._dedupe_events(turn_events)
                    
                    # Sanity check: warn if too many events (likely sentence-level fragmentation)
                    if extraction_mode == 'idea' and len(turn_events) > 20:
                        self.log_message("⚠️  WARNING: Turn %d produced %d events (>20), likely fragmenting too much. Consider reviewing extraction prompt.", 
                                       i, len(turn_events))
                    
                    all_events.extend(turn_events)
                    self.log_message("Turn %d: Extracted %d events", i, len(turn_events))
                    
                    # If streaming, send progress update
                    if stream:
                        self._send_streaming_chunk({
                            "type": "turn_complete",
                            "turn": i,
                            "turn_id": turn_id,
                            "role": turn_role,
                            "total_turns": len(turns),
                            "events": turn_events,
                            "events_count": len(turn_events)
                        })
                except Exception as e:
                    self.log_message("Turn %d: Failed to parse response: %s. Content preview: %s", 
                                   i, str(e), content[:200])
                    # If streaming, send error update
                    if stream:
                        self._send_streaming_chunk({
                            "type": "turn_error",
                            "turn": i,
                            "turn_id": turn_id,
                            "role": turn_role,
                            "error": str(e)
                        })
                    # Continue with next turn
                    continue
            
            total_elapsed = time.time() - total_start_time
            self.log_message("Total processing time: %.2f seconds for %d turns, extracted %d events", 
                           total_elapsed, len(turns), len(all_events))
            
            # Final sanity check: warn if total events exceed reasonable threshold
            if extraction_mode == 'idea' and len(all_events) > 20 * len(turns):
                self.log_message("⚠️  WARNING: Total events (%d) significantly exceeds expected range for %d turns. Extraction may be fragmenting too much.", 
                               len(all_events), len(turns))
            
            # Store extracted events
            if conversation_id and all_events:
                self.storage.ingest_events(conversation_id, all_events)
            
            # If streaming, send final update
            if stream:
                self._send_streaming_chunk({
                    "type": "complete",
                    "success": True,
                    "events": all_events,
                    "count": len(all_events),
                    "conversation_id": conversation_id,
                    "turns_processed": len(turns),
                    "processing_time": round(total_elapsed, 2)
                })
                self._send_streaming_end()
            else:
                self._send_json(200, {
                    "success": True,
                    "events": all_events,
                    "count": len(all_events),
                    "conversation_id": conversation_id,
                    "turns_processed": len(turns),
                    "processing_time": round(total_elapsed, 2)
                })
        except Exception as e:
            self._send_error(500, f"Extract failed: {str(e)}")
    
    def _handle_summary(self, data):
        """Summarize conversation turns - processes each turn separately (one turn per call)"""
        try:
            turns = data.get('turns', [])
            conversation_id = data.get('conversation_id')
            
            self.log_message("Summary request received: conversation_id=%s, turns=%d", 
                           conversation_id or 'default', len(turns))
            
            if not turns:
                self._send_error(400, "No turns provided")
                return
            
            # Check if client wants streaming response
            stream = data.get('stream', False)
            
            # Get model provider (default: 'local_llm' for summary)
            model_provider = data.get('model_provider', 'local_llm')
            model_name = data.get('model', None)  # Optional model name for local_llm
            self.log_message("Using model provider: %s", model_provider)
            if model_name:
                self.log_message("Using model: %s", model_name)
            
            # Process each turn separately (like extract)
            all_summaries = []
            import time
            total_start_time = time.time()
            
            # If streaming, send progress updates
            if stream:
                self._send_streaming_header()
            
            for i, turn in enumerate(turns, 1):
                # Ensure turn_id is set
                if 'turn_id' not in turn:
                    turn['turn_id'] = i
                
                turn_role = turn.get('role', 'unknown')
                turn_text = turn.get('raw_text', '')
                turn_id = turn.get('turn_id', i)
                
                self.log_message("Processing summary for turn %d/%d (turn_id=%d): role=%s, text_length=%d", 
                               i, len(turns), turn_id, turn_role, len(turn_text))
                
                # Build summary prompt for single turn
                turn_with_id = dict(turn)
                turn_with_id['turn_id'] = turn_id
                prompt = self._build_summary_prompt([turn_with_id])
                self.log_message("Turn %d summary prompt length: %d characters, %d words", 
                               i, len(prompt), len(prompt.split()))
                
                # Save prompt to log directory
                prompt_file = str(get_timestamped_filename(
                    prefix=f"turn{i}_summary_prompt",
                    suffix=".txt",
                    subdir="inputs"
                ))
                with open(prompt_file, 'w', encoding='utf-8') as f:
                    f.write(prompt)
                self.log_message("Turn %d summary prompt saved to: %s", i, prompt_file)
                
                # Call LLM for this turn
                provider_name = "Codex" if model_provider == 'codex' else "Local LLM"
                self.log_message("Calling %s for turn %d summary...", provider_name, i)
                turn_start_time = time.time()
                
                if model_provider == 'local_llm':
                    llm_response = call_local_llm(
                        prompt=prompt,
                        model=model_name,  # Use provided model name or None (defaults to qwen7b-work)
                        temperature=0.1,
                        max_tokens=4000
                    )
                else:
                    # Default to codex
                    llm_response = call_codex(
                        prompt=prompt,
                        temperature=0.1,
                        max_tokens=4000
                    )
                
                turn_elapsed = time.time() - turn_start_time
                self.log_message("Turn %d %s summary response received in %.2f seconds", i, provider_name, turn_elapsed)
                
                # Check for errors
                if 'error' in llm_response:
                    error_msg = llm_response['error']
                    self.log_message("Turn %d %s summary error: %s", i, provider_name, error_msg)
                    # Continue with next turn instead of failing completely
                    if stream:
                        self._send_streaming_chunk({
                            "type": "turn_error",
                            "turn": i,
                            "turn_id": turn_id,
                            "role": turn_role,
                            "error": error_msg
                        })
                    continue
                
                # Extract content from response
                content = llm_response.get('choices', [{}])[0].get('message', {}).get('content', '')
                if not content:
                    self.log_message("Turn %d: Empty summary response, skipping", i)
                    if stream:
                        self._send_streaming_chunk({
                            "type": "turn_error",
                            "turn": i,
                            "turn_id": turn_id,
                            "role": turn_role,
                            "error": "Empty summary response"
                        })
                    continue
                
                self.log_message("Turn %d summary response length: %d characters", i, len(content))
                self.log_message("Turn %d %s summary output:\n%s", i, provider_name, content)
                self.log_message("Turn %d --- End of Summary output ---", i)
                
                # Save output to log directory
                output_file = str(get_timestamped_filename(
                    prefix=f"turn{i}_summary_output",
                    suffix=".txt",
                    subdir="outputs"
                ))
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                self.log_message("Turn %d summary output saved to: %s", i, output_file)
                
                # Create summary event (similar to extract events)
                summary_event = {
                    "turn_id": turn_id,
                    "role": turn_role,
                    "event_type": "summary",
                    "text": content
                }
                
                all_summaries.append(summary_event)
                self.log_message("Turn %d: Generated summary", i)
                
                # If streaming, send progress update
                if stream:
                    self._send_streaming_chunk({
                        "type": "turn_complete",
                        "turn": i,
                        "turn_id": turn_id,
                        "role": turn_role,
                        "total_turns": len(turns),
                        "summary": summary_event,
                        "summary_count": len(all_summaries)
                    })
            
            total_elapsed = time.time() - total_start_time
            self.log_message("Total summary processing time: %.2f seconds for %d turns, generated %d summaries", 
                           total_elapsed, len(turns), len(all_summaries))
            
            # Store summaries as events (similar to extract)
            if conversation_id and all_summaries:
                self.storage.ingest_events(conversation_id, all_summaries)
            
            # If streaming, send final update
            if stream:
                self._send_streaming_chunk({
                    "type": "complete",
                    "success": True,
                    "summaries": all_summaries,
                    "count": len(all_summaries),
                    "conversation_id": conversation_id,
                    "turns_processed": len(turns),
                    "processing_time": round(total_elapsed, 2)
                })
                self._send_streaming_end()
            else:
                self._send_json(200, {
                    "success": True,
                    "summaries": all_summaries,
                    "count": len(all_summaries),
                    "conversation_id": conversation_id,
                    "turns_processed": len(turns),
                    "processing_time": round(total_elapsed, 2)
                })
        except (BrokenPipeError, OSError) as e:
            # Client disconnected, log but don't raise
            self.log_message("Client disconnected during summary processing: %s", str(e))
        except Exception as e:
            # Try to send error, but handle BrokenPipeError if client already disconnected
            try:
                self._send_error(500, f"Summary failed: {str(e)}")
            except (BrokenPipeError, OSError):
                self.log_message("Client disconnected while sending summary error response")
    
    def _build_summary_prompt(self, turns):
        """Build summary prompt from turns
        
        Args:
            turns: List of conversation turns (typically one turn with user and assistant messages)
        """
        # Load summary prompt template
        current_dir = Path(__file__).parent.absolute()
        workspace_root = current_dir.parent.parent
        prompt_file = workspace_root / "llm_modle" / "prompt" / "summary.txt"
        
        # Alternative: use absolute path if relative doesn't work
        if not prompt_file.exists():
            workspace_path = os.environ.get('WORKSPACE_PATH', '/Users/rshao/work/code_repos/infra_oncall_mgt/chatgpt_flow')
            prompt_file = Path(workspace_path) / "llm_modle" / "prompt" / "summary.txt"
        
        if not prompt_file.exists():
            # Fallback: use inline prompt template
            prompt_template = """Task:
Summarize this conversation turn using bullet points.

Purpose:
Help recall what was discussed in this turn without missing any important points.

Rules:
- Use bullet points format
- List what the USER said (key points)
- List what the ASSISTANT said (key points)
- Do NOT omit any important sections or topics
- Preserve the main ideas and context
- Be concise but comprehensive

Output format:
Use bullet points with clear sections:
- User said:
  • [point 1]
  • [point 2]
  • ...

- Assistant said:
  • [point 1]
  • [point 2]
  • ...

Input:

"""
        else:
            with open(prompt_file, 'r', encoding='utf-8') as f:
                prompt_template = f.read()
        
        # Build conversation text from turns
        conversation_text = ""
        for turn in turns:
            role = turn.get('role', 'unknown')
            text = turn.get('raw_text', '') or turn.get('text', '')
            turn_id = turn.get('turn_id', '')
            
            if text:
                if turn_id:
                    conversation_text += f"[Turn {turn_id}] [{role.upper()}]: {text}\n\n"
                else:
                    conversation_text += f"[{role.upper()}]: {text}\n\n"
        
        # Combine template with conversation
        full_prompt = prompt_template + conversation_text
        
        return full_prompt
    
    def _build_extraction_prompt(self, turns, extraction_mode='idea'):
        """Build extraction prompt from turns (typically one turn per call)
        
        Args:
            turns: List of conversation turns (typically one turn)
            extraction_mode: 'idea' for idea-level extraction (default) or 'sentence' for sentence-level
        """
        # Since we process one turn at a time, turns should typically have length 1
        turn = turns[0] if turns else {}
        turn_role = turn.get('role', 'unknown')
        turn_text = turn.get('raw_text', '')
        turn_num = turn.get('turn_id', 1)
        
        if extraction_mode == 'idea':
            # Idea-level extraction prompt (v2) - avoids sentence-level fragmentation
            return f"""You are an extraction engine that produces IDEA-LEVEL events from a single conversation turn.

Your goal is NOT sentence extraction.
Your goal is to identify a SMALL number of semantically complete IDEA UNITS.

DEFINITION:
An IDEA UNIT is a group of sentences that together express ONE coherent intent, rule, requirement, plan, or claim.
If multiple sentences reinforce or elaborate the same idea, they MUST be merged into ONE event.

TASK:
Analyze the following SINGLE conversation turn and extract idea-level events.

CORE RULES (VERY IMPORTANT):
1. Do NOT extract events at sentence level.
2. Each event MUST represent a complete idea, not a fragment.
3. If several sentences express the same idea, consolidate them into ONE event.
4. You MAY remove redundancy, but MUST preserve the original meaning.
5. You MUST NOT add interpretation, inference, or new wording.
6. Prefer copying original sentences and combining them verbatim when possible.
7. If an idea spans a long paragraph, extract it as ONE event.

EVENT COUNT GUIDANCE:
- A long turn should usually result in 5–15 events, NOT dozens.
- If you produce more than 20 events, you are likely fragmenting too much.

EVENT TYPES (choose ONE per event):
- fact
- assumption
- concept
- constraint
- question
- claim
- revision
- unresolved

OUTPUT FORMAT (JSON array ONLY):
[
  {{
    "turn_id": {turn_num},
    "role": "{turn_role}",
    "event_type": "<type>",
    "text": "<full idea-level text, preserving original wording as much as possible>"
  }}
]

STRICT CONSTRAINTS:
- Return ONLY valid JSON.
- No markdown, no explanation.
- Do NOT split checklists or step lists into separate events unless they represent DIFFERENT ideas.
- Do NOT label meta-instructions like "Step 1 / Step 2" as separate events unless the step itself is the core idea.
- Do NOT create separate events for code blocks, JSON examples, or formatting that are part of explaining ONE idea.
- Merge all sentences that together explain a single step, requirement, or concept into ONE event.

EXAMPLES OF WRONG (sentence-level - DO NOT DO THIS):
- Creating separate events for: "Step 1: Create manifest.json", "manifest.json should contain...", "Here's the JSON structure..."
- These should be ONE event because they all explain "how to create manifest.json"

EXAMPLES OF CORRECT (idea-level):
- ONE event for: "Step 1: Create manifest.json. The file should contain manifest_version: 3, name, version, permissions, etc. [include full JSON structure]"
- ONE event for: "MVP success criteria: 1) Intercept ChatGPT conversations, 2) Store structured events as JSON, 3) Display timeline view"

Turn to analyze:
[{turn_role.upper()}] {turn_text}"""
        else:
            # Legacy sentence-level extraction (for debugging)
            return f"""Extract structured events from this conversation turn. Break it into multiple discrete events.

RULES:
- DO NOT return the entire turn as one event - break it into multiple events
- Each event = ONE distinct idea/fact/question/constraint/concept
- Preserve original wording - do NOT summarize
- Extract explicit information only - do NOT infer

EVENT TYPES: fact, assumption, concept, constraint, question, claim, revision, unresolved

OUTPUT (JSON array only):
[
  {{"turn_id": {turn_num}, "role": "{turn_role}", "event_type": "fact", "text": "excerpt from turn"}},
  {{"turn_id": {turn_num}, "role": "{turn_role}", "event_type": "constraint", "text": "another excerpt"}}
]

Turn:
[{turn_role.upper()}] {turn_text}

Return ONLY JSON array:"""
    
    def _parse_extraction_response(self, content):
        """Parse extraction response from Codex"""
        # Clean and extract JSON
        cleaned = content.strip()
        cleaned = cleaned.replace('```json', '').replace('```', '').strip()
        
        # Find JSON array
        import re
        array_match = re.search(r'\[[\s\S]*\]', cleaned)
        if array_match:
            cleaned = array_match.group(0)
        
        # Fix common JSON issues
        cleaned = re.sub(r',(\s*[}\]])', r'\1', cleaned)
        
        try:
            events = json.loads(cleaned)
            if isinstance(events, list):
                return events
            elif isinstance(events, dict) and 'events' in events:
                return events['events']
        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse JSON: {e}")
        
        return []

    def _dedupe_events(self, events):
        """Remove duplicate events from a single turn response."""
        seen = set()
        deduped = []
        for event in events:
            text = (event.get('text') or '').strip()
            if not text:
                continue
            event['text'] = text
            key = (
                event.get('turn_id'),
                event.get('role'),
                event.get('event_type'),
                text
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(event)
        return deduped
    
    def _send_json(self, status, data):
        """Send JSON response"""
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())
        except (BrokenPipeError, OSError) as e:
            # Client disconnected, log but don't raise
            self.log_message("Client disconnected while sending JSON response: %s", str(e))
        except Exception as e:
            # Log other errors but don't raise to avoid double exception handling
            self.log_message("Error sending JSON response: %s", str(e))
    
    def _send_error(self, status, message):
        """Send error response"""
        try:
            self._send_json(status, {"success": False, "error": message})
        except (BrokenPipeError, OSError) as e:
            # Client disconnected, log but don't raise
            self.log_message("Client disconnected while sending error response: %s", str(e))
        except Exception as e:
            # Log other errors but don't raise
            self.log_message("Error sending error response: %s", str(e))
    
    def _send_streaming_header(self):
        """Send SSE headers for streaming response"""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Connection', 'keep-alive')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
    
    def _send_streaming_chunk(self, data):
        """Send a streaming chunk (SSE format)"""
        chunk = f"data: {json.dumps(data)}\n\n"
        try:
            self.wfile.write(chunk.encode())
            self.wfile.flush()
        except (BrokenPipeError, OSError) as e:
            # Client disconnected, this is normal for streaming
            self.log_message("Client disconnected during streaming (normal): %s", str(e))
        except Exception as e:
            self.log_message("Error sending streaming chunk: %s", str(e))
    
    def _send_streaming_end(self):
        """Send end marker for streaming"""
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
    
    def log_message(self, format, *args):
        """Override to log to both stderr and file"""
        message = f"[Agent Runtime] {format % args}"
        # Write to stderr (for console)
        sys.stderr.write(message + "\n")
        # Write to log file
        try:
            write_log(message, get_agent_runtime_log_file())
        except Exception as e:
            # If file write fails, at least log to stderr
            sys.stderr.write(f"[Log Error] Failed to write to log file: {e}\n")


def create_handler(storage):
    """Create request handler with storage"""
    def handler(*args, **kwargs):
        return AgentRequestHandler(*args, storage=storage, **kwargs)
    return handler


def run_server(port=17777, db_path=None):
    """Run the Agent Runtime server"""
    # Initialize storage
    if db_path is None:
        db_path = Path.home() / '.llm_sidecar' / 'agent_runtime.db'
    
    db_path.parent.mkdir(parents=True, exist_ok=True)
    storage = Storage(db_path)
    
    # Create server
    handler = create_handler(storage)
    server = HTTPServer(('localhost', port), handler)
    
    print(f"🚀 LLM Sidecar Agent Runtime starting on http://localhost:{port}")
    print(f"📦 Storage: {db_path}")
    print(f"✅ Ready to receive requests")
    print(f"\nEndpoints:")
    print(f"  POST http://localhost:{port}/ingest")
    print(f"  POST http://localhost:{port}/verify")
    print(f"  POST http://localhost:{port}/extract")
    print(f"  POST http://localhost:{port}/summary")
    print(f"  GET  http://localhost:{port}/status")
    print(f"\nPress Ctrl+C to stop")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down server...")
        server.shutdown()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='LLM Sidecar Agent Runtime')
    parser.add_argument('--port', type=int, default=17777, help='Server port')
    parser.add_argument('--db', type=str, help='Database path')
    args = parser.parse_args()
    
    run_server(port=args.port, db_path=args.db)
