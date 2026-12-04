# AWS setup for the S3 landing zone

These steps are done in the operator's own AWS account. Never paste an access key, secret key or password into a chat, a notebook, the README or a commit.

## 1. Account (10 to 20 minutes)

1. Sign up at https://aws.amazon.com/free/ and choose the **Free plan** if asked. You may be asked for a payment card and a phone number for verification.
2. Sign in to the console as the root user **once**, for the next three steps only.
3. **Budget alert first.** Billing and Cost Management > Budgets > Create budget > "Zero spend budget" (or a monthly cost budget of $1) with your email. This project should cost cents, paid from the sign-up credits; the alert is there in case something is misconfigured.
4. Turn on MFA for the root user (IAM > Security recommendations).

## 2. Bucket (5 minutes)

1. S3 > Create bucket.
2. Region: pick one and remember it (for example `ap-south-1`, Mumbai). Some newer regions must be enabled before use; the defaults are fine.
3. Name: globally unique, lowercase, for example `quake-lakehouse-raw-<your-initials>-<4 random digits>`.
4. Leave **Block all public access** on. Leave everything else at its default.

## 3. A user that can do one thing (10 minutes)

The extractor needs to write objects into this one bucket and nothing else. Do not give it your root keys or an administrator policy.

1. IAM > Policies > Create policy > JSON. Paste the policy below, replacing `YOUR-BUCKET-NAME` in both places. Name it `quake-lakehouse-landing-write`.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "WriteAndReadLandingObjects",
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:AbortMultipartUpload"],
      "Resource": "arn:aws:s3:::YOUR-BUCKET-NAME/*"
    },
    {
      "Sid": "ListLandingBucket",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::YOUR-BUCKET-NAME"
    }
  ]
}
```

2. IAM > Users > Create user. Name: `quake-extractor`. Do **not** give console access. Attach the policy you just created, directly.
3. Open the user > Security credentials > Create access key > "Local code". Copy the access key ID and the secret access key. The secret is shown once.

Why each permission: `PutObject` writes the raw file and manifest; `AbortMultipartUpload` lets a failed large upload clean up after itself; `GetObject` and `ListBucket` let you verify what was written. There is no delete permission, so this key cannot destroy the landing zone.

## 4. Credentials on your laptop (5 minutes)

Create the folder `C:\Users\<you>\.aws` and, inside it, a file named `credentials` (no extension) containing:

```
[default]
aws_access_key_id = <your access key id>
aws_secret_access_key = <your secret access key>
```

and a file named `config` containing:

```
[default]
region = <your bucket's region, e.g. ap-south-1>
```

boto3 reads these automatically. They live outside the repository, so they cannot be committed by accident.

## 5. Run it

```
pip install boto3
$env:PYTHONPATH = "src"
$env:QUAKE_S3_BUCKET = "<your bucket name>"
python -m quake_lakehouse.extract
```

Then check in the S3 console that objects exist under `raw/usgs/ingest_date=YYYY-MM-DD/` and `manifests/usgs/ingest_date=YYYY-MM-DD/`.

## 6. Afterwards

- If you ever paste a key somewhere by mistake: IAM > Users > quake-extractor > Security credentials > deactivate and delete that key, then create a new one.
- When the project is finished and you no longer need daily runs, delete the access key. The bucket can stay.

## Security design

- **Least privilege.** The extractor uses an IAM user with one narrow policy, never root or administrator keys. A leaked key can write to one bucket and cannot delete anything.
- **Private bucket.** "Block public access" stays on, so no bucket or object policy can expose the raw data publicly.
- **Keys outside the repository.** Credentials live in `~/.aws/credentials`, not in code or `.env` files, so they cannot be committed by accident.
- **Partitioned prefixes.** Objects go under `ingest_date=YYYY-MM-DD/`. Query engines read `key=value` folders as partitions, so a job can read one day without listing everything.
- **In production,** long-lived keys would be replaced by an IAM role assumed by the compute that runs the job.
