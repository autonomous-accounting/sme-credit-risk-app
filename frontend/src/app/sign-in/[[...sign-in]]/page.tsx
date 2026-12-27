import { SignIn } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import { CLERK_ENABLED } from "@/lib/auth";

export default function SignInPage() {
  if (!CLERK_ENABLED) redirect("/");
  return (
    <div className="flex min-h-[70vh] items-center justify-center">
      <SignIn />
    </div>
  );
}
