"""
Local LLM client - calls the run_llm script for local ollama models
"""

import json
import subprocess
import tempfile
import os
from pathlib import Path
from log_utils import get_timestamped_filename, write_log, get_llm_model_log_dir


def call_local_llm(prompt: str, model: str = None, temperature: float = 0.1, max_tokens: int = 4000) -> dict:
    """
    Call local LLM using the run_llm script
    
    Args:
        prompt: The prompt text to send
        model: Model name (default: qwen7b-work, as set in run_llm)
        temperature: Not used by run_llm, kept for compatibility
        max_tokens: Not used by run_llm, kept for compatibility
    
    Returns OpenAI-compatible format:
    {
        "choices": [{
            "message": {
                "role": "assistant",
                "content": "..."
            }
        }]
    }
    """
    # Find the run_llm script path
    # It should be at: chatgpt_flow/llm_modle/run_llm
    # From agent_runtime, we need to go up two levels
    current_dir = Path(__file__).parent.absolute()
    workspace_root = current_dir.parent.parent
    run_llm_script = workspace_root / "llm_modle" / "run_llm"
    
    # Alternative: use absolute path if relative doesn't work
    if not run_llm_script.exists():
        # Try using workspace path from environment or default
        workspace_path = os.environ.get('WORKSPACE_PATH', '/Users/rshao/work/code_repos/infra_oncall_mgt/chatgpt_flow')
        run_llm_script = Path(workspace_path) / "llm_modle" / "run_llm"
    
    if not run_llm_script.exists():
        return {
            "error": f"run_llm script not found at: {run_llm_script}"
        }
    
    # Make sure script is executable
    try:
        os.chmod(run_llm_script, 0o755)
    except:
        pass  # Ignore if chmod fails (e.g., on Windows or if already executable)
    
    # Create output file in log directory
    output_file = str(get_timestamped_filename(
        prefix="local_llm_output",
        suffix=".txt",
        subdir="outputs"
    ))
    
    try:
        # Save prompt to log directory
        prompt_file = str(get_timestamped_filename(
            prefix="local_llm_prompt",
            suffix=".txt",
            subdir="inputs"
        ))
        with open(prompt_file, 'w', encoding='utf-8') as f:
            f.write(prompt)
        
        log_msg = f"[Local LLM Client] Prompt saved to: {prompt_file}\n"
        log_msg += f"[Local LLM Client] Prompt length: {len(prompt)} characters, {len(prompt.split())} words\n"
        write_log(log_msg)
        write_log(f"[Local LLM Client] Prompt full content:\n{prompt}\n")
        write_log("[Local LLM Client] --- End of prompt ---\n")
        
        # Build run_llm exec command
        # Usage: run_llm exec "prompt" -o output_file -m model
        cmd = [str(run_llm_script), 'exec', '-o', output_file]
        
        # Add model if specified
        if model:
            cmd.extend(['-m', model])
        
        # Add the prompt (as a string argument)
        cmd.append(prompt)
        
        # Log command
        log_msg = f"[Local LLM Client] Running: {run_llm_script} exec -o {output_file}\n"
        log_msg += f"[Local LLM Client] Command: {' '.join(cmd[:3])} [prompt from argument]\n"
        write_log(log_msg)
        
        # Run run_llm exec
        # Note: run_llm writes to both stdout and the output file
        # We'll read from the output file to get the result
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300  # 5 minutes timeout for local models
        )
        
        log_msg = f"[Local LLM Client] Command completed: returncode={result.returncode}\n"
        if result.stderr:
            log_msg += f"[Local LLM Client] stderr: {result.stderr[:500]}\n"
        if result.stdout:
            log_msg += f"[Local LLM Client] stdout: {result.stdout[:500]}\n"
        write_log(log_msg)
        
        if result.returncode != 0:
            error_msg = f"run_llm command failed (returncode={result.returncode})"
            if result.stderr:
                error_msg += f": {result.stderr[:500]}"
            elif result.stdout:
                error_msg += f": {result.stdout[:500]}"
            write_log(f"[Local LLM Client] {error_msg}\n")
            return {
                "error": error_msg
            }
        
        # Try to read from output file first, fallback to stdout if file doesn't exist
        content = None
        
        # First, try reading from output file
        if os.path.exists(output_file):
            try:
                with open(output_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                write_log(f"[Local LLM Client] Read content from output file: {output_file} (length: {len(content)})\n")
            except Exception as e:
                write_log(f"[Local LLM Client] Failed to read output file: {e}\n")
                content = None
        else:
            write_log(f"[Local LLM Client] Output file does not exist: {output_file}\n")
            write_log(f"[Local LLM Client] Checking stdout as fallback...\n")
        
        # Fallback: read from stdout if file doesn't exist or is empty
        if not content or len(content) == 0:
            if result.stdout:
                # Extract content from stdout (remove ANSI escape codes and tee messages)
                stdout_lines = result.stdout.split('\n')
                # Filter out ANSI escape codes and tee status messages
                cleaned_lines = []
                for line in stdout_lines:
                    # Skip ANSI escape sequences (spinner, etc.)
                    if '\x1b[' in line or '\u001b[' in line:
                        continue
                    # Skip tee status messages
                    if 'Output saved to:' in line or line.strip() == '':
                        continue
                    cleaned_lines.append(line)
                content = '\n'.join(cleaned_lines).strip()
                write_log(f"[Local LLM Client] Read content from stdout (fallback, length: {len(content)})\n")
            else:
                # Provide detailed diagnostic information
                error_msg = "run_llm did not produce output file and stdout is empty"
                error_msg += f"\nOutput file path: {output_file}"
                error_msg += f"\nOutput file exists: {os.path.exists(output_file)}"
                error_msg += f"\nReturn code: {result.returncode}"
                error_msg += f"\nStdout length: {len(result.stdout) if result.stdout else 0}"
                error_msg += f"\nStderr length: {len(result.stderr) if result.stderr else 0}"
                if result.stderr:
                    error_msg += f"\nStderr: {result.stderr[:500]}"
                write_log(f"[Local LLM Client] ERROR: {error_msg}\n")
                return {
                    "error": error_msg
                }
        
        if not content or len(content) == 0:
            return {
                "error": "run_llm produced empty output"
            }
        
        # Save content to output file (ensure it's written)
        try:
            os.makedirs(os.path.dirname(output_file), exist_ok=True)
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(content)
            write_log(f"[Local LLM Client] Content saved to output file: {output_file}\n")
        except Exception as e:
            write_log(f"[Local LLM Client] Warning: Failed to save to output file: {e}\n")
        
        # Log output
        log_msg = f"[Local LLM Client] Output length: {len(content)} characters\n"
        log_msg += f"[Local LLM Client] Output preview (first 500 chars): {content[:500]}...\n"
        write_log(log_msg)
        write_log(f"[Local LLM Client] Output full content:\n{content}\n")
        write_log("[Local LLM Client] --- End of Local LLM output ---\n")
        
        # Return in OpenAI-compatible format
        return {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": content
                }
            }]
        }
            
    except subprocess.TimeoutExpired:
        return {
            "error": "run_llm command timed out after 300 seconds"
        }
    except Exception as e:
        return {
            "error": f"Local LLM call failed: {str(e)}"
        }
    finally:
        # Files are now in log directory, no need to clean up
        pass

