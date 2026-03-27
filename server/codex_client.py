"""
Codex client - directly calls the codex command
"""

import json
import subprocess
import tempfile
import os
from log_utils import get_timestamped_filename, write_log


def call_codex(prompt: str, model: str = None, temperature: float = 0.1, max_tokens: int = 4000) -> dict:
    """
    Call Codex using the codex command directly
    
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
    # Create output file in log directory
    output_file = str(get_timestamped_filename(
        prefix="codex_output",
        suffix=".txt",
        subdir="outputs"
    ))
    
    try:
        # Save prompt to log directory
        prompt_file = str(get_timestamped_filename(
            prefix="codex_prompt",
            suffix=".txt",
            subdir="inputs"
        ))
        with open(prompt_file, 'w', encoding='utf-8') as f:
            f.write(prompt)
        
        log_msg = f"[Codex Client] Prompt saved to: {prompt_file}\n"
        log_msg += f"[Codex Client] Prompt length: {len(prompt)} characters, {len(prompt.split())} words\n"
        write_log(log_msg)
        write_log(f"[Codex Client] Prompt full content:\n{prompt}\n")
        write_log("[Codex Client] --- End of prompt ---\n")
        
        # Build codex exec command
        cmd = ['codex', 'exec', '--json', '-o', output_file]
        
        # Add model if specified
        if model:
            cmd.extend(['-m', model])
        
        # Add the prompt
        cmd.append(prompt)
        
        # Log command
        log_msg = f"[Codex Client] Running: codex exec --json -o {output_file}\n"
        log_msg += f"[Codex Client] Command: {' '.join(cmd[:4])} [prompt from argument]\n"
        write_log(log_msg)
        
        # Run codex exec
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180  # Increased timeout for longer prompts
        )
        
        log_msg = f"[Codex Client] Command completed: returncode={result.returncode}\n"
        if result.stderr:
            log_msg += f"[Codex Client] stderr: {result.stderr[:500]}\n"
        write_log(log_msg)
        
        if result.returncode != 0:
            return {
                "error": f"Codex command failed: {result.stderr or result.stdout}"
            }
        
        # Read the output file
        if os.path.exists(output_file):
            with open(output_file, 'r') as f:
                content = f.read().strip()
            
            # Log codex output
            log_msg = f"[Codex Client] Output length: {len(content)} characters\n"
            log_msg += f"[Codex Client] Output preview (first 500 chars): {content[:500]}...\n"
            write_log(log_msg)
            write_log(f"[Codex Client] Output full content:\n{content}\n")
            write_log("[Codex Client] --- End of Codex output ---\n")
            
            # Output file is already in the log directory, just write content
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(content)
            write_log(f"[Codex Client] Codex output saved to: {output_file}\n")
            
            # Return in OpenAI-compatible format
            return {
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": content
                    }
                }]
            }
        else:
            return {
                "error": "Codex did not produce output file"
            }
            
    except subprocess.TimeoutExpired:
        return {
            "error": "Codex command timed out after 120 seconds"
        }
    except Exception as e:
        return {
            "error": f"Codex call failed: {str(e)}"
        }
    finally:
        # Files are now in log directory, no need to clean up
        pass

