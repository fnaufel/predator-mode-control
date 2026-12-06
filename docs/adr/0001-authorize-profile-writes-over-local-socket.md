# Authorize profile writes over a local socket

The controller will accept profile-change requests through a root-owned Unix socket in a root-controlled runtime directory, restricted to a dedicated `predator` group. This gives the unprivileged CLI and GUI a narrow local control path without a root desktop process or repeated authorization prompts. The service will check peer credentials, accept only known operations and canonical profile values, and keep passive reads independent of the socket; administrators grant or revoke control through group membership.
