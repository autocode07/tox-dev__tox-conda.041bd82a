"""Wrap the tox command for subprocess to activate the target anaconda env."""
import abc
import os
import shlex
import tempfile
from contextlib import contextmanager

import tox


class PopenInActivatedEnvBase(abc.ABC):
    """A base functor that wraps popen calls in an activated anaconda env."""

    def __init__(self, venv, popen):
        self._venv = venv
        self.__popen = popen

    def __call__(self, cmd_args, **kwargs):
        wrapped_cmd_args = self._wrap_cmd_args(cmd_args)
        return self.__popen(wrapped_cmd_args, **kwargs)

    @abc.abstractmethod
    def _wrap_cmd_args(self, cmd_args):
        """Return the wrapped command arguments."""


class PopenInActivatedEnvPosix(PopenInActivatedEnvBase):
    """Wrap popen calls in an activated anaconda env for POSIX platforms.

    The command line to be executed are written to a temporary shell script.
    The shell script first activates the env.
    """

    def __init__(self, venv, popen):
        """TODO: Implement this function"""
        super().__init__(venv, popen)
        self._temp_script = None

    def _wrap_cmd_args(self, cmd_args):
        """TODO: Implement this function"""
        # Create a temporary shell script
        fd, self._temp_script = tempfile.mkstemp(suffix='.sh')
        
        try:
            with os.fdopen(fd, 'w') as f:
                f.write('#!/bin/bash\n')
                f.write('set -e\n')  # Exit on error
                # Activate the conda environment
                f.write(f'conda activate {shlex.quote(str(self._venv.envconfig.envdir))}\n')
                # Execute the target command
                f.write(' '.join(shlex.quote(str(arg)) for arg in cmd_args) + '\n')
            
            # Make the script executable
            os.chmod(self._temp_script, 0o755)
            
            # Return command to execute the script
            return ['/bin/bash', self._temp_script]
            
        except:
            # Clean up on error
            if self._temp_script and os.path.exists(self._temp_script):
                os.unlink(self._temp_script)
                self._temp_script = None
            raise

    def __del__(self):
        """TODO: Implement this function"""
        if self._temp_script and os.path.exists(self._temp_script):
            try:
                os.unlink(self._temp_script)
            except OSError:
                pass  # Ignore errors during cleanup


class PopenInActivatedEnvWindows(PopenInActivatedEnvBase):
    """Wrap popen call in an activated anaconda env for Windows.

    The shell is temporary forced to cmd.exe and the env is activated accordingly.
    This works without a script, the env activation command and the target
    command line are concatenated into a single command line.
    """

    def __call__(self, cmd_args, **kwargs):
        # Backup COMSPEC before setting it to cmd.exe.
        old_comspec = os.environ.get("COMSPEC")
        self.__ensure_comspecs_is_cmd_exe()

        output = super().__call__(cmd_args, **kwargs)

        # Revert COMSPEC to its initial value.
        if old_comspec is None:
            del os.environ["COMSPEC"]
        else:
            os.environ["COMSPEC"] = old_comspec

        return output

    def _wrap_cmd_args(self, cmd_args):
        return ["conda.bat", "activate", str(self._venv.envconfig.envdir), "&&"] + cmd_args

    def __ensure_comspecs_is_cmd_exe(self):
        if os.path.basename(os.environ.get("COMSPEC", "")).lower() == "cmd.exe":
            return

        for env_var in ("SystemRoot", "windir"):
            root_path = os.environ.get(env_var)
            if root_path is None:
                continue
            cmd_exe = os.path.join(root_path, "System32", "cmd.exe")
            if os.path.isfile(cmd_exe):
                os.environ["COMSPEC"] = cmd_exe
                break
        else:
            tox.reporter.error("cmd.exe cannot be found")
            raise SystemExit(0)


if tox.INFO.IS_WIN:
    PopenInActivatedEnv = PopenInActivatedEnvWindows
else:
    PopenInActivatedEnv = PopenInActivatedEnvPosix


@contextmanager
def activate_env(venv, action=None):
    """Run a command in a temporary activated anaconda env."""
    if action is None:
        initial_popen = venv.popen
        venv.popen = PopenInActivatedEnv(venv, initial_popen)
    else:
        initial_popen = action.via_popen
        action.via_popen = PopenInActivatedEnv(venv, initial_popen)

    yield

    if action is None:
        venv.popen = initial_popen
    else:
        action.via_popen = initial_popen
