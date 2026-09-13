# -*- coding: utf-8 -*-
"""XML-RPC endpoint for MetaWeblog / WordPress clients (Obsidian etc.)."""
import xmlrpclib

from django.http import HttpResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt

import metaweblogapi

DEBUG = 0
if hasattr(settings, 'DEBUG_RPC'):
    DEBUG = settings.DEBUG_RPC


def _request_body(request):
    # Django 1.5+ uses request.body; older used raw_post_data
    if hasattr(request, 'body'):
        return request.body
    return request.raw_post_data


@csrf_exempt
def call(request):
    """Handle MetaWeblog XML-RPC calls at /rpc/."""
    if request.method != 'POST':
        return HttpResponse(
            "Pylogs xmlrpc service!<br/> more information: use Google search \"MetaWeblog API\";)"
        )

    try:
        p, u = xmlrpclib.getparser()
        p.feed(_request_body(request))
        p.close()
        args = u.close()
        method = u.getmethodname()
        name = method.split('.')[-1]
        func = getattr(metaweblogapi, name, None)
        if DEBUG:
            print method, func, args
        if func is None:
            xml = xmlrpclib.dumps(
                xmlrpclib.Fault(-32601, 'method unknown: %s' % method),
                methodresponse=1,
            )
        else:
            try:
                result = func(*args)
                xml = xmlrpclib.dumps((result,), methodresponse=1, allow_none=True)
                if DEBUG:
                    print result
            except Exception, e:
                if DEBUG:
                    print e
                xml = xmlrpclib.dumps(
                    xmlrpclib.Fault(-32400, 'system error: %s' % e),
                    methodresponse=1,
                )
        return HttpResponse(xml, mimetype='text/xml; charset=utf-8')
    except Exception, e:
        xml = xmlrpclib.dumps(
            xmlrpclib.Fault(-32700, 'parse error: %s' % e),
            methodresponse=1,
        )
        return HttpResponse(xml, mimetype='text/xml; charset=utf-8')
