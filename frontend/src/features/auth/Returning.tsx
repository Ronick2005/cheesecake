import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useNavigate } from "react-router";
import { api, unwrap } from "../../api/client";
import { refresh } from "../../api/queries";
import { toast, toastError } from "../../lib/toast";
import { firstStep, takePlace } from "../../session/first-step";

/** Back from GitHub or Google. Asks the server what came of it, then goes to where we were. */
export function Returning() {
  const navigate = useNavigate();
  const { data, error } = useQuery({
    queryKey: ["returning"],
    queryFn: () => unwrap(api.POST("/api/oauth/finish")),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
  });
  useEffect(() => {
    if (error) toastError(error);
    else if (data?.step === "connected") {
      toast(`Connected ${data.account}`);
      void refresh("security");
    } else if (data) firstStep.set(data);
    if (data || error) void navigate(takePlace(), { replace: true });
  }, [data, error, navigate]);
  return null;
}
