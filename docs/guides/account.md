# Teacher accounts and settings

## Register and verify

From Teacher sign in, choose Create an account. Register your name, email and password, then use the verification email before working in the teacher workspace. Use Resend verification email if needed. Administrators can bootstrap the first verified operator account as described in [deployment](deployment.md).

## Sign in, sign out and recover a password

Sign in with your verified email/password. Sign out from the workspace header on a shared device. **Forgot password?** sends a one-use reset flow through the installation's configured email backend. If mail does not arrive, check spam and contact the installation administrator; console-only development email does not deliver to a real mailbox.

## Edit your name

Open the account-settings icon in the header. Save a new display name. It updates sharing attribution and your teacher identity immediately.

## Change your password

Enter your current password and matching new-password confirmation. The current session stays signed in; other login sessions are invalidated. Keep the new password in your normal secure password manager.

## Change your email

Enter the new email and current password. The old address remains your login until you verify the one-use link at the new address. The confirmation expires after 24 hours. You can cancel a pending change using the current password. Mail transport failure preserves the existing login rather than leaving you with an inaccessible address.

## Access and security

Teacher accounts do not double as student accounts. Resource permissions are checked on the server, including after sharing changes. SEB supervisor passwords, student passwords and recovery credentials are separate tools; changing your teacher password does not reset student accounts.
